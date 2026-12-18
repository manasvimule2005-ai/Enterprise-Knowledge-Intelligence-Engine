"""Access control: translate user role + department into allowed retrieval filters.

Confidentiality levels (ascending):
  public → internal → confidential → restricted

RBAC rules:
  employee  → sees public + internal docs in their own department
  manager   → sees public + internal + confidential docs in their department
  admin     → sees all confidentiality levels, all departments

ABAC extension: a user can be granted explicit access to extra departments.
"""
from __future__ import annotations

from typing import List, Optional

CONFIDENTIALITY_LEVELS = ["public", "internal", "confidential", "restricted"]
_LEVEL_INDEX = {level: i for i, level in enumerate(CONFIDENTIALITY_LEVELS)}


def get_allowed_confidentialities(role: str) -> List[str]:
    """Return confidentiality levels visible to a given role."""
    if role == "admin":
        return CONFIDENTIALITY_LEVELS
    if role == "manager":
        return ["public", "internal", "confidential"]
    # employee (default)
    return ["public", "internal"]


def get_department_filter(
    role: str,
    department: str,
    extra_departments: Optional[List[str]] = None,
) -> Optional[List[str]]:
    """Return list of departments to filter on, or None for unrestricted (admin)."""
    if role == "admin":
        return None  # no department restriction
    allowed = [department]
    if extra_departments:
        allowed.extend(extra_departments)
    # Shared/cross-department docs
    allowed.append("general")
    return list(set(allowed))


def build_acl_filters(
    role: str,
    department: str,
    extra_departments: Optional[List[str]] = None,
) -> dict:
    """Build the filter dict passed to vector/BM25 search."""
    return {
        "department_filter": get_department_filter(role, department, extra_departments),
        "confidentiality_filter": get_allowed_confidentialities(role),
    }


def can_access_document(
    role: str,
    user_department: str,
    doc_department: str,
    doc_confidentiality: str,
) -> bool:
    """Strict RBAC+ABAC check for reading/viewing a document."""
    if role == "admin":
        return True
    allowed_levels = get_allowed_confidentialities(role)
    if doc_confidentiality not in allowed_levels:
        return False
    if doc_confidentiality == "public":
        return True
    allowed_depts = get_department_filter(role, user_department) or []
    return doc_department in allowed_depts


def can_upload_document(
    role: str,
    user_department: str,
    target_department: str,
    target_confidentiality: str,
) -> bool:
    """Strict RBAC+ABAC check for uploading/reprocessing a document."""
    if role == "admin":
        return True
    if role != "manager":
        return False
    if target_confidentiality == "restricted":
        return False
    allowed_depts = get_department_filter(role, user_department) or []
    return target_department in allowed_depts or target_confidentiality == "public"
