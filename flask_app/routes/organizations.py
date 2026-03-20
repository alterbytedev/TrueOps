from __future__ import annotations

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import login_required

from app_db import (
    User,
    create_organization,
    db,
    get_internal_org_id,
    get_organization_by_id,
    list_organizations,
    soft_delete_organization,
    update_organization,
)
from app_db.models import ChangeRequest, ServiceDeskTicket
from flask_app.routes.permissions import admin_required

bp = Blueprint("organizations", __name__)


def _parse_nullable_int(raw: str | None) -> int | None:
    if raw is None:
        return None
    s = raw.strip()
    if not s:
        return None
    try:
        return int(s)
    except ValueError:
        return None


def _get_active_users():
    return User.query.filter(User.is_active.is_(True)).order_by(User.username.asc()).all()


@bp.route("/organizations")
@login_required
@admin_required()
def organizations_index():
    search = (request.args.get("search") or "").strip() or None
    org_type = (request.args.get("org_type") or "").strip() or ""
    status = (request.args.get("status") or "").strip() or ""
    page = request.args.get("page", type=int, default=1)
    per_page = request.args.get("per_page", type=int, default=25)

    org_result = list_organizations(
        search=search,
        org_type=org_type if org_type else None,
        status=status if status else None,
        page=page,
        per_page=per_page,
    )
    internal_org_id = get_internal_org_id()

    per_page_options = [10, 25, 50, 100]

    return render_template(
        "organizations/index.html",
        organizations=org_result["items"],
        total=org_result["total"],
        per_page=org_result["per_page"],
        per_page_options=per_page_options,
        page=org_result["page"],
        has_next=org_result["has_next"],
        has_prev=org_result["has_prev"],
        total_pages=org_result["total_pages"],
        internal_org_id=internal_org_id,
        search=search,
        org_type=org_type,
        status=status,
    )


@bp.route("/organizations/fragments/list")
@login_required
@admin_required()
def fragment_list():
    if not request.headers.get("HX-Request"):
        return redirect(
            url_for(
                "organizations.organizations_index",
                search=request.args.get("search"),
                org_type=request.args.get("org_type"),
                status=request.args.get("status"),
                page=request.args.get("page"),
                per_page=request.args.get("per_page"),
            )
        )

    search = (request.args.get("search") or "").strip() or None
    org_type = (request.args.get("org_type") or "").strip() or ""
    status = (request.args.get("status") or "").strip() or ""
    page = request.args.get("page", type=int, default=1)
    per_page = request.args.get("per_page", type=int, default=25)

    org_result = list_organizations(
        search=search,
        org_type=org_type if org_type else None,
        status=status if status else None,
        page=page,
        per_page=per_page,
    )

    return render_template(
        "organizations/_list_fragment.html",
        organizations=org_result["items"],
        total=org_result["total"],
        per_page=org_result["per_page"],
        page=org_result["page"],
        has_next=org_result["has_next"],
        has_prev=org_result["has_prev"],
        total_pages=org_result["total_pages"],
        search=search,
        org_type=org_type,
        status=status,
    )


@bp.route("/organizations/create", methods=["GET", "POST"])
@login_required
@admin_required()
def organizations_create():
    users = _get_active_users()
    internal_org_id = get_internal_org_id()

    if request.method == "POST":
        org_id_display = (request.form.get("org_id_display") or "").strip()
        org_type = (request.form.get("org_type") or "").strip().lower()
        legal_name = (request.form.get("legal_name") or "").strip()
        short_name = (request.form.get("short_name") or "").strip()
        tax_id = (request.form.get("tax_id") or "").strip() or None
        sla_tier = (request.form.get("sla_tier") or "Standard").strip() or "Standard"
        status = (request.form.get("status") or "active").strip().lower() or "active"

        address_street = (request.form.get("address_street") or "").strip() or None
        city = (request.form.get("city") or "").strip() or None
        province = (request.form.get("province") or "").strip() or None
        postal_code = (request.form.get("postal_code") or "").strip() or None
        website_url = (request.form.get("website_url") or "").strip() or None

        account_manager_id = _parse_nullable_int(request.form.get("account_manager_id"))

        if not org_id_display or not org_type or not legal_name or not short_name:
            flash("Organization requires org_id_display, org_type, legal_name, and short_name.")
            return redirect(url_for("organizations.organizations_create"))

        try:
            org = create_organization(
                org_id_display=org_id_display,
                org_type=org_type,
                legal_name=legal_name,
                short_name=short_name,
                tax_id=tax_id,
                sla_tier=sla_tier,
                status=status,
                address_street=address_street,
                city=city,
                province=province,
                postal_code=postal_code,
                website_url=website_url,
                account_manager_id=account_manager_id,
            )
        except Exception as exc:
            db.session.rollback()
            flash(f"Failed to create organization: {exc}")
            return redirect(url_for("organizations.organizations_create"))

        flash(f"Organization {org.org_id_display} created.")
        return redirect(url_for("organizations.organizations_view", org_id=org.id))

    return render_template(
        "organizations/create.html",
        users=users,
        internal_org_id=internal_org_id,
    )


@bp.route("/organizations/<org_id>")
@login_required
@admin_required()
def organizations_view(org_id: str):
    org = get_organization_by_id(org_id)
    if not org:
        abort(404)

    users = _get_active_users()
    members = [u for u in users if u.organization_id == org.id]
    tickets_count = ServiceDeskTicket.query.filter_by(organization_id=org.id).count()
    visible_tickets_count = ServiceDeskTicket.query.filter_by(
        organization_id=org.id, is_customer_visible=True
    ).count()
    changes_count = ChangeRequest.query.filter_by(organization_id=org.id).count()
    visible_changes_count = ChangeRequest.query.filter_by(
        organization_id=org.id, is_customer_visible=True
    ).count()

    recent_tickets = (
        ServiceDeskTicket.query.filter_by(organization_id=org.id)
        .order_by(ServiceDeskTicket.updated_at.desc())
        .limit(10)
        .all()
    )
    recent_changes = (
        ChangeRequest.query.filter_by(organization_id=org.id)
        .order_by(ChangeRequest.updated_at.desc())
        .limit(10)
        .all()
    )

    return render_template(
        "organizations/view.html",
        organization=org,
        users=users,
        members=members,
        tickets_count=tickets_count,
        visible_tickets_count=visible_tickets_count,
        changes_count=changes_count,
        visible_changes_count=visible_changes_count,
        recent_tickets=recent_tickets,
        recent_changes=recent_changes,
        internal_org_id=get_internal_org_id(),
    )


@bp.route("/organizations/edit/<org_id>", methods=["GET", "POST"])
@login_required
@admin_required()
def organizations_edit(org_id: str):
    org = get_organization_by_id(org_id)
    if not org:
        abort(404)

    users = _get_active_users()
    internal_org_id = get_internal_org_id()
    is_internal = org.id == internal_org_id

    if request.method == "POST":
        if is_internal:
            flash("Internal organization cannot be edited.")
            return redirect(url_for("organizations.organizations_view", org_id=org.id))

        org_id_display = (request.form.get("org_id_display") or "").strip()
        org_type = (request.form.get("org_type") or "").strip().lower()
        legal_name = (request.form.get("legal_name") or "").strip()
        short_name = (request.form.get("short_name") or "").strip()
        tax_id = (request.form.get("tax_id") or "").strip() or None
        sla_tier = (request.form.get("sla_tier") or "Standard").strip() or "Standard"
        status = (request.form.get("status") or "active").strip().lower() or "active"

        address_street = (request.form.get("address_street") or "").strip() or None
        city = (request.form.get("city") or "").strip() or None
        province = (request.form.get("province") or "").strip() or None
        postal_code = (request.form.get("postal_code") or "").strip() or None
        website_url = (request.form.get("website_url") or "").strip() or None

        account_manager_id = _parse_nullable_int(request.form.get("account_manager_id"))

        try:
            update_organization(
                org,
                org_id_display=org_id_display,
                org_type=org_type,
                legal_name=legal_name,
                short_name=short_name,
                tax_id=tax_id,
                sla_tier=sla_tier,
                status=status,
                address_street=address_street,
                city=city,
                province=province,
                postal_code=postal_code,
                website_url=website_url,
                account_manager_id=account_manager_id,
            )
        except Exception as exc:
            db.session.rollback()
            flash(f"Failed to update organization: {exc}")
            return redirect(url_for("organizations.organizations_edit", org_id=org.id))

        flash(f"Organization {org.org_id_display} updated.")
        return redirect(url_for("organizations.organizations_view", org_id=org.id))

    return render_template(
        "organizations/edit.html",
        organization=org,
        users=users,
        internal_org_id=internal_org_id,
        is_internal=is_internal,
    )


@bp.route("/organizations/delete/<org_id>", methods=["POST"])
@login_required
@admin_required()
def organizations_delete(org_id: str):
    org = get_organization_by_id(org_id)
    if not org:
        abort(404)

    internal_org_id = get_internal_org_id()
    if org.id == internal_org_id:
        flash("Internal organization cannot be deleted.")
        return redirect(url_for("organizations.organizations_view", org_id=org.id))

    try:
        soft_delete_organization(org)
    except Exception as exc:
        db.session.rollback()
        flash(f"Failed to delete organization: {exc}")
        return redirect(url_for("organizations.organizations_view", org_id=org.id))

    flash(f"Organization {org.org_id_display} set to inactive.")
    return redirect(url_for("organizations.organizations_index"))
