# Role-Based Access Control (RBAC)

**Idea:** users never get permissions directly. They get a *role*, and the role
decides what they can do. Changing what an Author can do means changing one
rule, not editing every user.

## Roles in this project

| Role     | Who                         | Articles (web + API)                         | Manage users |
|----------|-----------------------------|----------------------------------------------|--------------|
| `admin`  | site owners                 | read, create, edit/delete **any**            | yes          |
| `editor` | editorial staff             | read, create, edit/delete **any**            | no           |
| `author` | writers                     | read, create, edit/delete **own** only       | no           |
| `viewer` | everyone else (the default) | read only                                    | no           |

Anonymous visitors can read published content and nothing else.

## Where each layer lives

| Layer | Code | Purpose |
|-------|------|---------|
| Data  | `accounts.models.Profile.role` | single source of truth for a user's role |
| Sync  | `accounts/signals.py` | mirrors the role onto Django `Group`s (`Editor`, `Author`, `Viewer`) so the existing DRF `ArticlePermission` keeps working |
| Views | `accounts/decorators.py` (`role_required`, `RoleRequiredMixin`) | per-view checks, return 403 |
| URLs  | `accounts/middleware.py` (`RoleAccessMiddleware`) | blanket rules by URL prefix (`ROLE_PROTECTED_PATHS`) |
| Templates | `{% load role_tags %}` + `has_role` filter | show or hide links and buttons |

Front-end checks are a convenience; the **server-side** checks (views,
middleware, DRF permissions) are what actually protect data.

## Two kinds of administrator

| Who | Where | Purpose |
|-----|-------|---------|
| `admin` role | `/manage/` (custom dashboard) | everyday management: users and roles, article moderation, subscribers, activity log |
| superuser | `/admin/` (Django admin) | low-level data access and creating the first admin; `is_staff` alone is **not** enough |

`accounts.admin_site.SuperuserAdminSite` enforces the superuser rule.
