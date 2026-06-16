"""Asana agent tools — REST API 1.0.

Tool coverage is aligned with https://github.com/roychri/mcp-server-asana (see src/tools/ and
asana-client-wrapper.ts): workspaces, My Tasks, workspace task search, projects, sections, tasks,
stories, tags, and task dependencies.
"""
import json
import re
from typing import Any

import httpx
from langchain_core.tools import tool

ASANA_API = "https://app.asana.com/api/1.0"


def _asana_error_message(exc: httpx.HTTPStatusError) -> str:
    status = exc.response.status_code
    try:
        body = exc.response.json()
        errs = body.get("errors", [])
        msg = errs[0].get("message", "") if errs else ""
    except Exception:
        msg = ""
    if status == 401:
        return (
            "ERROR 401 Unauthorized: The Asana token is invalid or revoked. "
            "Update ASANA_ACCESS_TOKEN on the server."
        )
    if status == 402:
        return (
            "ERROR 402 Payment Required: Workspace task search requires a premium Asana workspace "
            "or team (see Asana API docs for /workspaces/{gid}/tasks/search)."
        )
    if status == 403:
        return f"ERROR 403 Forbidden: {msg or 'Insufficient scope or workspace access.'}"
    if status == 404:
        return f"ERROR 404 Not Found: {msg or 'Resource GID may be wrong.'}"
    return f"ERROR {status}: {msg or str(exc)}"


def _truncate(s: str, max_len: int = 8000) -> str:
    if len(s) <= max_len:
        return s
    return s[: max_len - 20] + "\n… (truncated)"


def _task_line(t: dict[str, Any]) -> str:
    assignee = (t.get("assignee") or {}).get("name") or "unassigned"
    due = t.get("due_on") or "—"
    check = "✓" if t.get("completed") else "○"
    return (
        f"- {check} **{t.get('name', '?')}** — due: {due}, assignee: {assignee} "
        f"(gid: `{t.get('gid', '')}`) {t.get('permalink_url', '')}"
    )


def _merge_extra_query_params(
    base: dict[str, Any],
    extra_params_json: str,
) -> dict[str, Any]:
    if not extra_params_json.strip():
        return base
    try:
        extra = json.loads(extra_params_json)
    except json.JSONDecodeError as e:
        raise ValueError(f"extra_params_json must be valid JSON object: {e}") from e
    if not isinstance(extra, dict):
        raise ValueError("extra_params_json must be a JSON object")
    out = {**base}
    for k, v in extra.items():
        if v is None:
            continue
        if isinstance(v, str):
            out[str(k)] = v
        elif isinstance(v, bool):
            out[str(k)] = str(v).lower()
        else:
            out[str(k)] = str(v)
    return out


def make_tools(asana_access_token: str) -> list:
    """Create Asana tools bound to the server's bearer token (PAT or OAuth)."""
    _headers = {
        "Authorization": f"Bearer {asana_access_token}",
        "Accept": "application/json",
    }
    _json_headers = {**_headers, "Content-Type": "application/json"}

    async def _resolve_assignee_gid(client: httpx.AsyncClient, assignee: str) -> str | None:
        a = assignee.strip()
        if not a:
            return None
        if a.lower() == "me":
            r = await client.get(
                f"{ASANA_API}/users/me",
                headers=_headers,
                params={"opt_fields": "gid"},
                timeout=20,
            )
            r.raise_for_status()
            return str(r.json().get("data", {}).get("gid", "")) or None
        return a

    async def _get_paginated_projects(
        client: httpx.AsyncClient,
        workspace_gid: str,
        *,
        archived: bool = False,
    ) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "workspace": workspace_gid,
            "archived": str(archived).lower(),
            "opt_fields": "name,permalink_url,archived",
            "limit": 100,
        }
        all_rows: list[dict[str, Any]] = []
        offset: str | None = None
        for _ in range(50):
            if offset:
                params["offset"] = offset
            r = await client.get(f"{ASANA_API}/projects", headers=_headers, params=params, timeout=30)
            r.raise_for_status()
            body = r.json()
            all_rows.extend(body.get("data", []))
            nxt = body.get("next_page")
            if not nxt or not nxt.get("offset"):
                break
            offset = nxt["offset"]
        return all_rows

    # ----- Workspaces (asana_list_workspaces) -----

    @tool
    async def list_workspaces() -> str:
        """List Asana workspaces. Returns GIDs and names (mcp: asana_list_workspaces)."""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{ASANA_API}/workspaces",
                    headers=_headers,
                    params={"opt_fields": "name,is_organization"},
                    timeout=20,
                )
                resp.raise_for_status()
                data = resp.json().get("data", [])
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        if not data:
            return "No workspaces found."
        lines = [f"- **{w['name']}** (gid: `{w['gid']}`)" for w in data]
        return "\n".join(lines)

    # ----- My Tasks (asana_get_my_tasks) -----

    @tool
    async def get_my_tasks(
        workspace_gid: str,
        completed_since: str = "now",
        opt_fields: str = "name,completed,due_on,permalink_url,assignee.name,assignee_section.name",
    ) -> str:
        """Tasks from the authenticated user's My Tasks list for a workspace (mcp: asana_get_my_tasks).

        `completed_since`: use `now` for incomplete tasks only, or an ISO 8601 time for completed tasks.
        """
        try:
            async with httpx.AsyncClient() as client:
                utl = await client.get(
                    f"{ASANA_API}/users/me/user_task_list",
                    headers=_headers,
                    params={"workspace": workspace_gid, "opt_fields": "gid,name"},
                    timeout=20,
                )
                utl.raise_for_status()
                utl_gid = utl.json().get("data", {}).get("gid")
                if not utl_gid:
                    return "Could not resolve My Tasks list for this workspace."
                tparams: dict[str, Any] = {
                    "opt_fields": opt_fields,
                    "limit": 50,
                }
                if completed_since.strip():
                    tparams["completed_since"] = completed_since.strip()
                tr = await client.get(
                    f"{ASANA_API}/user_task_lists/{utl_gid}/tasks",
                    headers=_headers,
                    params=tparams,
                    timeout=30,
                )
                tr.raise_for_status()
                data = tr.json().get("data", [])
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        if not data:
            return "No tasks in My Tasks (or none returned)."
        return "\n".join(_task_line(t) for t in data)

    # ----- Workspace task search (asana_search_tasks) — premium workspace may be required -----

    @tool
    async def search_tasks_in_workspace(
        workspace_gid: str,
        text: str = "",
        completed: str = "",
        projects_any: str = "",
        assignee_any: str = "",
        sort_by: str = "",
        sort_ascending: str = "",
        limit: int = 30,
        extra_params_json: str = "",
    ) -> str:
        """Advanced task search in a workspace (mcp: asana_search_tasks). May return 402 without premium.

        Optional filters: `completed` true/false; comma-separated `projects_any`, `assignee_any` (use `me`).
        For rare filters pass a JSON object of query keys (e.g. `due_on.before`) as `extra_params_json`.
        """
        try:
            params: dict[str, Any] = {
                "limit": min(max(limit, 1), 100),
                "opt_fields": "name,completed,due_on,permalink_url,assignee.name",
            }
            if text.strip():
                params["text"] = text.strip()
            if completed.strip().lower() in ("true", "false"):
                params["completed"] = completed.strip().lower()
            if projects_any.strip():
                params["projects.any"] = projects_any.strip()
            if assignee_any.strip():
                params["assignee.any"] = assignee_any.strip()
            if sort_by.strip():
                params["sort_by"] = sort_by.strip()
            if sort_ascending.strip().lower() in ("true", "false"):
                params["sort_ascending"] = sort_ascending.strip().lower()
            params = _merge_extra_query_params(params, extra_params_json)
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{ASANA_API}/workspaces/{workspace_gid}/tasks/search",
                    headers=_headers,
                    params=params,
                    timeout=30,
                )
                resp.raise_for_status()
                data = resp.json().get("data", [])
        except ValueError as e:
            return str(e)
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        if not data:
            return "No tasks matched."
        return "\n".join(_task_line(t) for t in data)

    # ----- Projects (search / get / sections / counts) -----

    @tool
    async def list_projects_in_workspace(workspace_gid: str) -> str:
        """List active projects in a workspace (first page; use search_projects_by_name to filter)."""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{ASANA_API}/projects",
                    headers=_headers,
                    params={
                        "workspace": workspace_gid,
                        "opt_fields": "name,permalink_url,archived",
                        "limit": 50,
                    },
                    timeout=20,
                )
                resp.raise_for_status()
                data = resp.json().get("data", [])
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        active = [p for p in data if not p.get("archived")]
        if not active:
            return "No active projects in this workspace (or none returned)."
        lines = [
            f"- **{p['name']}** (gid: `{p['gid']}`) — {p.get('permalink_url', '')}"
            for p in active[:40]
        ]
        return "\n".join(lines)

    @tool
    async def search_projects_by_name(workspace_gid: str, name_pattern: str, archived: bool = False) -> str:
        """Find projects whose names match a case-insensitive regex (mcp: asana_search_projects)."""
        try:
            rx = re.compile(name_pattern, re.I)
            async with httpx.AsyncClient() as client:
                all_p = await _get_paginated_projects(client, workspace_gid, archived=archived)
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        matched = [p for p in all_p if rx.search(p.get("name") or "")]
        if not matched:
            return f"No projects matching pattern `{name_pattern}`."
        lines = [f"- **{p['name']}** (gid: `{p['gid']}`) — {p.get('permalink_url', '')}" for p in matched[:50]]
        return "\n".join(lines)

    @tool
    async def get_project(project_gid: str, opt_fields: str = "name,notes,permalink_url,archived,color") -> str:
        """Get one project (mcp: asana_get_project)."""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{ASANA_API}/projects/{project_gid}",
                    headers=_headers,
                    params={"opt_fields": opt_fields},
                    timeout=20,
                )
                resp.raise_for_status()
                p = resp.json().get("data", {})
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return json.dumps(p, indent=2)[:12000]

    @tool
    async def get_project_task_counts(project_gid: str) -> str:
        """Task counts for a project (mcp: asana_get_project_task_counts)."""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{ASANA_API}/projects/{project_gid}/task_counts",
                    headers=_headers,
                    timeout=20,
                )
                resp.raise_for_status()
                data = resp.json().get("data", {})
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return json.dumps(data, indent=2)

    @tool
    async def get_project_sections(
        project_gid: str,
        opt_fields: str = "name,gid,project",
    ) -> str:
        """Sections/columns in a project (mcp: asana_get_project_sections)."""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{ASANA_API}/projects/{project_gid}/sections",
                    headers=_headers,
                    params={"opt_fields": opt_fields},
                    timeout=20,
                )
                resp.raise_for_status()
                rows = resp.json().get("data", [])
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        if not rows:
            return "No sections."
        return "\n".join(f"- **{s.get('name', '')}** (gid: `{s.get('gid', '')}`)" for s in rows)

    @tool
    async def create_project(
        workspace_gid: str,
        name: str,
        team_gid: str = "",
        notes: str = "",
        color: str = "",
        default_view: str = "",
    ) -> str:
        """Create a project in a workspace (mcp: asana_create_project). `team_gid` may be required in orgs."""
        data: dict[str, Any] = {"name": name, "workspace": workspace_gid}
        if team_gid.strip():
            data["team"] = team_gid.strip()
        if notes.strip():
            data["notes"] = _truncate(notes.strip(), 8000)
        if color.strip():
            data["color"] = color.strip()
        if default_view.strip():
            data["default_view"] = default_view.strip()
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{ASANA_API}/projects",
                    headers=_json_headers,
                    content=json.dumps({"data": data}),
                    timeout=20,
                )
                resp.raise_for_status()
                p = resp.json().get("data", {})
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return f"Created project **{p.get('name', name)}** (gid: `{p.get('gid', '')}`) {p.get('permalink_url', '')}"

    @tool
    async def update_project(
        project_gid: str,
        name: str = "",
        notes: str = "",
        color: str = "",
    ) -> str:
        """Update project fields (mcp: asana_update_project)."""
        data: dict[str, Any] = {}
        if name.strip():
            data["name"] = name.strip()
        if notes.strip():
            data["notes"] = _truncate(notes.strip(), 8000)
        if color.strip():
            data["color"] = color.strip()
        if not data:
            return "No fields to update."
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.put(
                    f"{ASANA_API}/projects/{project_gid}",
                    headers=_json_headers,
                    content=json.dumps({"data": data}),
                    timeout=20,
                )
                resp.raise_for_status()
                p = resp.json().get("data", {})
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return f"Updated project **{p.get('name', project_gid)}**."

    # ----- Tasks: list / get / create / update / subtasks / multi-get -----

    @tool
    async def get_tasks_for_project(
        project_gid: str,
        limit: int = 50,
        offset: str = "",
        opt_fields: str = "name,completed,due_on,permalink_url,assignee.name,memberships.section.name",
    ) -> str:
        """List tasks in a project with pagination (mcp: asana_get_tasks_for_project)."""
        try:
            params: dict[str, Any] = {
                "project": project_gid,
                "opt_fields": opt_fields,
                "limit": min(max(limit, 1), 100),
            }
            if offset.strip():
                params["offset"] = offset.strip()
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{ASANA_API}/tasks",
                    headers=_headers,
                    params=params,
                    timeout=30,
                )
                resp.raise_for_status()
                body = resp.json()
                data = body.get("data", [])
                next_p = body.get("next_page")
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        if not data:
            return "No tasks returned for this project."
        lines = [_task_line(t) for t in data]
        footer = ""
        if next_p and next_p.get("offset"):
            footer = f"\n\n_next_page.offset_ for more: `{next_p['offset']}`"
        return "\n".join(lines) + footer

    @tool
    async def get_task(task_gid: str, opt_fields: str = "name,notes,completed,due_on,permalink_url,assignee.name") -> str:
        """Full task record (mcp: asana_get_task)."""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{ASANA_API}/tasks/{task_gid}",
                    headers=_headers,
                    params={"opt_fields": opt_fields},
                    timeout=20,
                )
                resp.raise_for_status()
                t = resp.json().get("data", {})
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return json.dumps(t, indent=2)[:12000]

    @tool
    async def get_multiple_tasks(task_gids_csv: str, opt_fields: str = "name,completed,due_on,permalink_url") -> str:
        """Fetch up to 25 tasks by GID, comma-separated (mcp: asana_get_multiple_tasks_by_gid)."""
        gids = [x.strip() for x in task_gids_csv.split(",") if x.strip()][:25]
        if not gids:
            return "Provide at least one task GID."
        lines_out: list[str] = []
        try:
            async with httpx.AsyncClient() as client:
                for gid in gids:
                    r = await client.get(
                        f"{ASANA_API}/tasks/{gid}",
                        headers=_headers,
                        params={"opt_fields": opt_fields},
                        timeout=15,
                    )
                    r.raise_for_status()
                    t = r.json().get("data", {})
                    lines_out.append(_task_line(t))
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return "\n".join(lines_out)

    @tool
    async def get_subtasks(task_gid: str, opt_fields: str = "name,completed,due_on,gid") -> str:
        """Subtasks of a task (mcp: asana_get_subtasks)."""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{ASANA_API}/tasks/{task_gid}/subtasks",
                    headers=_headers,
                    params={"opt_fields": opt_fields},
                    timeout=20,
                )
                resp.raise_for_status()
                data = resp.json().get("data", [])
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        if not data:
            return "No subtasks."
        return "\n".join(_task_line(t) for t in data)

    @tool
    async def create_task(
        project_gid: str,
        name: str,
        notes: str = "",
        html_notes: str = "",
        due_on: str = "",
        assignee: str = "",
        parent_task_gid: str = "",
        resource_subtype: str = "default_task",
        custom_fields_json: str = "",
    ) -> str:
        """Create a task in a project (mcp: asana_create_task). Assignee may be `me` or a user GID."""
        data: dict[str, Any] = {
            "name": name,
            "projects": [project_gid],
            "resource_subtype": resource_subtype or "default_task",
        }
        if notes.strip():
            data["notes"] = _truncate(notes.strip(), 6000)
        elif html_notes.strip():
            data["html_notes"] = _truncate(html_notes.strip(), 6000)
        if due_on.strip():
            data["due_on"] = due_on.strip()
        if parent_task_gid.strip():
            data["parent"] = parent_task_gid.strip()
        if custom_fields_json.strip():
            try:
                cf = json.loads(custom_fields_json)
                if isinstance(cf, dict):
                    data["custom_fields"] = cf
            except json.JSONDecodeError:
                return "custom_fields_json must be valid JSON object."

        try:
            async with httpx.AsyncClient() as client:
                if assignee.strip():
                    ag = await _resolve_assignee_gid(client, assignee)
                    if ag:
                        data["assignee"] = ag
                resp = await client.post(
                    f"{ASANA_API}/tasks",
                    headers=_json_headers,
                    content=json.dumps({"data": data}),
                    timeout=20,
                )
                resp.raise_for_status()
                task = resp.json().get("data", {})
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return (
            f"Created task **{task.get('name', name)}** (gid: `{task.get('gid', '')}`) "
            f"{task.get('permalink_url', '')}"
        )

    @tool
    async def update_task(
        task_gid: str,
        name: str = "",
        notes: str = "",
        html_notes: str = "",
        due_on: str = "",
        assignee: str = "",
        completed: str = "",
        resource_subtype: str = "",
        parent_task_gid: str = "",
        custom_fields_json: str = "",
    ) -> str:
        """Update a task (mcp: asana_update_task). `completed`: true or false."""
        data: dict[str, Any] = {}
        if name.strip():
            data["name"] = name.strip()
        if notes.strip():
            data["notes"] = _truncate(notes.strip(), 6000)
        elif html_notes.strip():
            data["html_notes"] = _truncate(html_notes.strip(), 6000)
        if due_on.strip():
            data["due_on"] = due_on.strip()
        if completed.strip().lower() in ("true", "false"):
            data["completed"] = completed.strip().lower() == "true"
        if resource_subtype.strip():
            data["resource_subtype"] = resource_subtype.strip()
        if parent_task_gid.strip():
            data["parent"] = parent_task_gid.strip()
        if custom_fields_json.strip():
            try:
                cf = json.loads(custom_fields_json)
                if isinstance(cf, dict):
                    data["custom_fields"] = cf
            except json.JSONDecodeError:
                return "custom_fields_json must be valid JSON object."
        if not data and not assignee.strip():
            return "No fields to update."
        try:
            async with httpx.AsyncClient() as client:
                if assignee.strip():
                    ag = await _resolve_assignee_gid(client, assignee)
                    if ag:
                        data["assignee"] = ag
                resp = await client.put(
                    f"{ASANA_API}/tasks/{task_gid}",
                    headers=_json_headers,
                    content=json.dumps({"data": data}),
                    timeout=20,
                )
                resp.raise_for_status()
                task = resp.json().get("data", {})
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return f"Updated task **{task.get('name', task_gid)}**."

    @tool
    async def set_task_completed(task_gid: str, completed: bool) -> str:
        """Mark a task completed or reopen it."""
        payload = {"data": {"completed": completed}}
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.put(
                    f"{ASANA_API}/tasks/{task_gid}",
                    headers=_json_headers,
                    content=json.dumps(payload),
                    timeout=20,
                )
                resp.raise_for_status()
                task = resp.json().get("data", {})
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return f"Updated task **{task.get('name', task_gid)}**: completed={completed}"

    @tool
    async def create_subtask(
        parent_task_gid: str,
        name: str,
        notes: str = "",
        due_on: str = "",
        assignee: str = "",
    ) -> str:
        """Create a subtask under a parent task (mcp: asana_create_subtask)."""
        data: dict[str, Any] = {"name": name}
        if notes.strip():
            data["notes"] = _truncate(notes.strip(), 6000)
        if due_on.strip():
            data["due_on"] = due_on.strip()
        try:
            async with httpx.AsyncClient() as client:
                if assignee.strip():
                    ag = await _resolve_assignee_gid(client, assignee)
                    if ag:
                        data["assignee"] = ag
                resp = await client.post(
                    f"{ASANA_API}/tasks/{parent_task_gid}/subtasks",
                    headers=_json_headers,
                    content=json.dumps({"data": data}),
                    timeout=20,
                )
                resp.raise_for_status()
                task = resp.json().get("data", {})
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return f"Created subtask **{task.get('name', name)}** (gid: `{task.get('gid', '')}`)"

    @tool
    async def delete_task(task_gid: str) -> str:
        """Permanently delete a task (mcp: asana_delete_task)."""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.delete(f"{ASANA_API}/tasks/{task_gid}", headers=_headers, timeout=20)
                resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return "Task deleted."

    @tool
    async def add_project_to_task(
        task_gid: str,
        project_gid: str,
        section_gid: str = "",
        insert_after: str = "",
        insert_before: str = "",
    ) -> str:
        """Add an existing task to another project (mcp: asana_add_project_to_task)."""
        body: dict[str, Any] = {"data": {"project": project_gid}}
        if section_gid.strip():
            body["data"]["section"] = section_gid.strip()
        if insert_after.strip():
            body["data"]["insert_after"] = insert_after.strip()
        if insert_before.strip():
            body["data"]["insert_before"] = insert_before.strip()
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{ASANA_API}/tasks/{task_gid}/addProject",
                    headers=_json_headers,
                    content=json.dumps(body),
                    timeout=20,
                )
                resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return "Task added to project."

    @tool
    async def remove_project_from_task(task_gid: str, project_gid: str) -> str:
        """Remove a task from a project (mcp: asana_remove_project_from_task)."""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{ASANA_API}/tasks/{task_gid}/removeProject",
                    headers=_json_headers,
                    content=json.dumps({"data": {"project": project_gid}}),
                    timeout=20,
                )
                resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return "Task removed from project."

    @tool
    async def set_parent_for_task(
        task_gid: str,
        parent_gid: str,
        insert_after: str = "",
        insert_before: str = "",
    ) -> str:
        """Reparent a subtask (mcp: asana_set_parent_for_task)."""
        d: dict[str, Any] = {"parent": parent_gid}
        if insert_after.strip():
            d["insert_after"] = insert_after.strip()
        if insert_before.strip():
            d["insert_before"] = insert_before.strip()
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{ASANA_API}/tasks/{task_gid}/setParent",
                    headers=_json_headers,
                    content=json.dumps({"data": d}),
                    timeout=20,
                )
                resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return "Parent updated."

    @tool
    async def add_task_dependencies(task_gid: str, dependency_task_gids_csv: str) -> str:
        """Task GIDs this task depends on (mcp: asana_add_task_dependencies)."""
        deps = [x.strip() for x in dependency_task_gids_csv.split(",") if x.strip()]
        if not deps:
            return "Provide comma-separated dependency task GIDs."
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{ASANA_API}/tasks/{task_gid}/addDependencies",
                    headers=_json_headers,
                    content=json.dumps({"data": {"dependencies": deps}}),
                    timeout=20,
                )
                resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return "Dependencies added."

    @tool
    async def add_task_dependents(task_gid: str, dependent_task_gids_csv: str) -> str:
        """Task GIDs that depend on this task (mcp: asana_add_task_dependents)."""
        dps = [x.strip() for x in dependent_task_gids_csv.split(",") if x.strip()]
        if not dps:
            return "Provide comma-separated dependent task GIDs."
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{ASANA_API}/tasks/{task_gid}/addDependents",
                    headers=_json_headers,
                    content=json.dumps({"data": {"dependents": dps}}),
                    timeout=20,
                )
                resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return "Dependents added."

    # ----- Stories / comments -----

    @tool
    async def get_task_stories(task_gid: str, opt_fields: str = "type,text,created_at,created_by.name") -> str:
        """Comments and stories on a task (mcp: asana_get_task_stories)."""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{ASANA_API}/tasks/{task_gid}/stories",
                    headers=_headers,
                    params={"opt_fields": opt_fields, "limit": 50},
                    timeout=20,
                )
                resp.raise_for_status()
                rows = resp.json().get("data", [])
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        if not rows:
            return "No stories."
        return json.dumps(rows, indent=2)[:12000]

    @tool
    async def create_task_story(task_gid: str, text: str = "", html_text: str = "") -> str:
        """Add a comment (mcp: asana_create_task_story). Provide plain `text` or `html_text`."""
        if not text.strip() and not html_text.strip():
            return "Provide text or html_text."
        payload: dict[str, Any] = {"data": {}}
        if text.strip():
            payload["data"]["text"] = _truncate(text.strip(), 6000)
        else:
            payload["data"]["html_text"] = _truncate(html_text.strip(), 6000)
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{ASANA_API}/tasks/{task_gid}/stories",
                    headers=_json_headers,
                    content=json.dumps(payload),
                    timeout=20,
                )
                resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return "Story/comment added."

    # ----- Sections -----

    @tool
    async def create_section(project_gid: str, name: str) -> str:
        """Create a section in a project (mcp: asana_create_section)."""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{ASANA_API}/projects/{project_gid}/sections",
                    headers=_json_headers,
                    content=json.dumps({"data": {"name": name}}),
                    timeout=20,
                )
                resp.raise_for_status()
                s = resp.json().get("data", {})
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return f"Created section **{s.get('name', name)}** (gid: `{s.get('gid', '')}`)"

    @tool
    async def update_section(section_gid: str, name: str) -> str:
        """Rename a section (mcp: asana_update_section)."""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.put(
                    f"{ASANA_API}/sections/{section_gid}",
                    headers=_json_headers,
                    content=json.dumps({"data": {"name": name}}),
                    timeout=20,
                )
                resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return "Section updated."

    @tool
    async def delete_section(section_gid: str) -> str:
        """Delete a section (mcp: asana_delete_section)."""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.delete(f"{ASANA_API}/sections/{section_gid}", headers=_headers, timeout=20)
                resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return "Section deleted."

    @tool
    async def add_task_to_section(
        section_gid: str,
        task_gid: str,
        insert_before: str = "",
        insert_after: str = "",
    ) -> str:
        """Move/placement of a task in a section (mcp: asana_add_task_to_section)."""
        d: dict[str, Any] = {"task": task_gid}
        if insert_before.strip():
            d["insert_before"] = insert_before.strip()
        if insert_after.strip():
            d["insert_after"] = insert_after.strip()
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{ASANA_API}/sections/{section_gid}/addTask",
                    headers=_json_headers,
                    content=json.dumps({"data": d}),
                    timeout=20,
                )
                resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return "Task placed in section."

    # ----- Tags -----

    @tool
    async def get_tags_for_workspace(workspace_gid: str, limit: int = 50) -> str:
        """List tags in a workspace (mcp: asana_get_tags_for_workspace)."""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    f"{ASANA_API}/workspaces/{workspace_gid}/tags",
                    headers=_headers,
                    params={"limit": min(max(limit, 1), 100), "opt_fields": "name,color,gid"},
                    timeout=20,
                )
                resp.raise_for_status()
                rows = resp.json().get("data", [])
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        if not rows:
            return "No tags."
        return "\n".join(f"- **{t.get('name', '')}** (gid: `{t.get('gid', '')}`)" for t in rows)

    @tool
    async def add_tag_to_task(task_gid: str, tag_gid: str) -> str:
        """Add a tag to a task (mcp: asana_add_tag_to_task)."""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{ASANA_API}/tasks/{task_gid}/addTag",
                    headers=_json_headers,
                    content=json.dumps({"data": {"tag": tag_gid}}),
                    timeout=20,
                )
                resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return "Tag added."

    @tool
    async def remove_tag_from_task(task_gid: str, tag_gid: str) -> str:
        """Remove a tag from a task (mcp: asana_remove_tag_from_task)."""
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(
                    f"{ASANA_API}/tasks/{task_gid}/removeTag",
                    headers=_json_headers,
                    content=json.dumps({"data": {"tag": tag_gid}}),
                    timeout=20,
                )
                resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            return _asana_error_message(exc)
        return "Tag removed."

    return [
        list_workspaces,
        get_my_tasks,
        search_tasks_in_workspace,
        list_projects_in_workspace,
        search_projects_by_name,
        get_project,
        get_project_task_counts,
        get_project_sections,
        create_project,
        update_project,
        get_tasks_for_project,
        get_task,
        get_multiple_tasks,
        get_subtasks,
        create_task,
        update_task,
        set_task_completed,
        create_subtask,
        delete_task,
        add_project_to_task,
        remove_project_from_task,
        set_parent_for_task,
        add_task_dependencies,
        add_task_dependents,
        get_task_stories,
        create_task_story,
        create_section,
        update_section,
        delete_section,
        add_task_to_section,
        get_tags_for_workspace,
        add_tag_to_task,
        remove_tag_from_task,
    ]
