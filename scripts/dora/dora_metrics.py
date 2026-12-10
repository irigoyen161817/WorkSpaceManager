#!/usr/bin/env python3
"""Calcula las cuatro métricas DORA a partir de la API de GitHub.

Fuentes:
  - Deployments del entorno (por defecto "production") y sus estados: frecuencia de
    despliegue y despliegues fallidos.
  - Commits de cada despliegue (compare entre despliegues) y sus pull requests:
    lead time desde el primer commit del cambio hasta que opera en producción.
  - Issues con la etiqueta "incident" (las abre y cierra el workflow de monitorización):
    change failure rate y MTTR.

Uso: dora_metrics.py --repo owner/name [--env production] [--days 30] [--out dora]
Necesita GITHUB_TOKEN en el entorno. Escribe <out>.json y <out>.md.
"""
import argparse
import datetime as dt
import json
import os
import re
import statistics
import sys
import urllib.parse
import urllib.request

API = "https://api.github.com"
# Un despliegue requirió una corrección urgente si el siguiente viene de una PR con la etiqueta
# "hotfix" o es una reversión (título de PR o mensaje de commit que empieza por revert).
HOTFIX_LABEL = "hotfix"
CHANGE_FAILURE_LABELS = {"deployment-failure", "change-failure"}
REVERT = re.compile(r"^revert", re.IGNORECASE)


class GitHub:
    def __init__(self, repo, token):
        self.repo, self.token = repo, token
        self._pr_cache = {}

    def get(self, path, params=None):
        url = path if path.startswith("http") else f"{API}/repos/{self.repo}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        })
        with urllib.request.urlopen(req) as resp:
            return json.load(resp), resp.headers.get("Link", "")

    def paged(self, path, params=None):
        params = dict(params or {}, per_page=100)
        data, link = self.get(path, params)
        yield from data
        while 'rel="next"' in link:
            nxt = re.search(r'<([^>]+)>; rel="next"', link).group(1)
            data, link = self.get(nxt)
            yield from data

    def pulls_for_commit(self, sha):
        if sha not in self._pr_cache:
            self._pr_cache[sha], _ = self.get(f"/commits/{sha}/pulls")
        return self._pr_cache[sha]


def ts(value):
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


def hours(delta):
    return round(delta.total_seconds() / 3600, 2)


def level_df(per_week):
    # Niveles de la teoría (semana12): elite bajo demanda, high semanal-mensual,
    # medium mensual-semestral, low menos de una vez cada seis meses.
    if per_week >= 7:
        return "Elite"
    if per_week >= 1 / 4.3:
        return "High"
    if per_week >= 1 / 26:
        return "Medium"
    return "Low"


def level_lt(h):
    return "Elite" if h < 1 else "High" if h < 24 * 7 else "Medium" if h < 24 * 182 else "Low"


def level_mttr(h):
    return "Elite" if h < 1 else "High" if h < 24 else "Medium" if h < 24 * 7 else "Low"


def level_cfr(pct):
    return "Elite" if pct <= 15 else "High/Medium" if pct <= 30 else "Low"


def collect(gh, env, since):
    deployments = []
    for d in gh.paged("/deployments", {"environment": env}):
        created = ts(d["created_at"])
        if created < since:
            continue
        statuses, _ = gh.get(f"/deployments/{d['id']}/statuses")
        # GitHub marca como "inactive" el despliegue anterior cuando otro termina con
        # éxito: el resultado real es el último estado que no sea "inactive".
        final = next((s for s in statuses if s["state"] != "inactive"),
                     {"state": "pending", "created_at": d["created_at"]})
        deployments.append({
            "id": d["id"], "sha": d["sha"], "ref": d["ref"], "created_at": created,
            "state": final["state"], "finished_at": ts(final["created_at"]),
        })
    deployments.sort(key=lambda x: x["created_at"])

    incidents = []
    for i in gh.paged("/issues", {"labels": "incident", "state": "all", "since": since.isoformat()}):
        if "pull_request" in i:
            continue
        body = i.get("body") or ""
        sha = re.search(r"deployment:\s*([0-9a-f]{7,40})", body)
        incidents.append({
            "number": i["number"], "title": i["title"], "created_at": ts(i["created_at"]),
            "closed_at": ts(i["closed_at"]) if i.get("closed_at") else None,
            "sha": sha.group(1) if sha else None,
            "labels": {l["name"] for l in i.get("labels", [])},
        })
    return deployments, incidents


def lead_times(gh, deployments):
    """Lead time por cambio: desde el primer commit de su PR (o del commit si no hay PR)
    hasta que el despliegue que lo contiene termina con éxito."""
    result, previous = [], None
    for d in deployments:
        if d["state"] != "success":
            continue
        if previous is None:
            commits, _ = gh.get(f"/commits/{d['sha']}")
            commits = [commits]
        else:
            cmp, _ = gh.get(f"/compare/{previous}...{d['sha']}")
            commits = cmp.get("commits", [])
        changes = {}
        for c in commits:
            first = ts(c["commit"]["author"]["date"])
            prs = gh.pulls_for_commit(c["sha"])
            key = f"PR #{prs[0]['number']}" if prs else c["sha"][:7]
            if prs:
                pr_commits = list(gh.paged(f"/pulls/{prs[0]['number']}/commits"))
                first = min(ts(pc["commit"]["author"]["date"]) for pc in pr_commits)
            changes[key] = min(first, changes.get(key, first))
        for key, first in changes.items():
            result.append({"change": key, "deployment": d["id"],
                           "hours": hours(d["finished_at"] - first)})
        previous = d["sha"]
    return result


def is_hotfix(gh, sha):
    """El commit desplegado es un merge, así que se mira la PR que lo originó: su etiqueta
    hotfix o su título. Sin PR, el mensaje del propio commit."""
    prs = gh.pulls_for_commit(sha)
    if prs:
        pr = prs[0]
        return HOTFIX_LABEL in {l["name"] for l in pr.get("labels", [])} or bool(REVERT.match(pr["title"]))
    commit, _ = gh.get(f"/commits/{sha}")
    return bool(REVERT.match(commit["commit"]["message"]))


def failed_deployments(gh, deployments, incidents):
    """Un despliegue cuenta como fallido si termina en failure/error, si una incidencia
    atribuida al cambio lo referencia o si el siguiente despliegue es un hotfix (etiqueta)
    o un revert. El monitor anota en toda incidencia el commit desplegado, pero una caída
    no siempre la causa el cambio: solo cuentan las incidencias con la etiqueta
    deployment-failure, que pone el pipeline, o change-failure, que pone quien la resuelve."""
    caused = [i for i in incidents if i["sha"] and i["labels"] & CHANGE_FAILURE_LABELS]
    failed = set()
    for idx, d in enumerate(deployments):
        if d["state"] in ("failure", "error"):
            failed.add(d["id"])
        if any(d["sha"].startswith(i["sha"]) for i in caused):
            failed.add(d["id"])
        if idx + 1 < len(deployments) and is_hotfix(gh, deployments[idx + 1]["sha"]):
            failed.add(d["id"])
    return failed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--env", default="production")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--out", default="dora")
    args = ap.parse_args()

    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("Falta GITHUB_TOKEN")
    gh = GitHub(args.repo, token)
    now = dt.datetime.now(dt.timezone.utc)
    since = now - dt.timedelta(days=args.days)

    deployments, incidents = collect(gh, args.env, since)
    finished = [d for d in deployments if d["state"] in ("success", "failure", "error")]
    ok = [d for d in finished if d["state"] == "success"]
    weeks = args.days / 7

    per_week = len(ok) / weeks
    by_week = {}
    for d in ok:
        y, w, _ = d["finished_at"].isocalendar()
        by_week[f"{y}-W{w:02d}"] = by_week.get(f"{y}-W{w:02d}", 0) + 1

    lts = lead_times(gh, finished)
    lt_median = statistics.median([x["hours"] for x in lts]) if lts else None

    failed = failed_deployments(gh, finished, incidents)
    cfr = round(100 * len(failed) / len(finished), 1) if finished else None

    restored = [hours(i["closed_at"] - i["created_at"]) for i in incidents if i["closed_at"]]
    mttr = round(statistics.median(restored), 2) if restored else None

    report = {
        "repo": args.repo, "environment": args.env, "window_days": args.days,
        "generated_at": now.isoformat(timespec="seconds"),
        "deployment_frequency": {"successful": len(ok), "total": len(finished),
                                 "per_week": round(per_week, 2), "by_week": by_week,
                                 "level": level_df(per_week)},
        "lead_time_for_changes": {"median_hours": lt_median, "changes": lts,
                                  "level": level_lt(lt_median) if lt_median is not None else None},
        "change_failure_rate": {"percent": cfr, "failed": len(failed), "deployments": len(finished),
                                "level": level_cfr(cfr) if cfr is not None else None},
        "mean_time_to_restore": {"median_hours": mttr, "mean_hours":
                                 round(statistics.mean(restored), 2) if restored else None,
                                 "incidents": len(incidents), "open": sum(1 for i in incidents if not i["closed_at"]),
                                 "level": level_mttr(mttr) if mttr is not None else None},
    }
    with open(f"{args.out}.json", "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, default=str)

    def fmt(v, unit=""):
        return "sin datos" if v is None else f"{v}{unit}"

    md = [
        f"## Métricas DORA · {args.repo} · entorno `{args.env}` · últimos {args.days} días",
        "",
        "| Métrica | Valor | Nivel DORA |",
        "|---|---|---|",
        f"| Frecuencia de despliegue | {len(ok)} despliegues con éxito ({per_week:.2f}/semana) | {report['deployment_frequency']['level']} |",
        f"| Lead time for changes (mediana) | {fmt(lt_median, ' h')} · cambios: {len(lts)} | {fmt(report['lead_time_for_changes']['level'])} |",
        f"| Change failure rate | {fmt(cfr, ' %')} ({len(failed)} de {len(finished)}) | {fmt(report['change_failure_rate']['level'])} |",
        f"| MTTR (mediana) | {fmt(mttr, ' h')} · incidencias cerradas: {len(restored)} | {fmt(report['mean_time_to_restore']['level'])} |",
        "",
        f"Despliegues por semana: {', '.join(f'{k}: {v}' for k, v in sorted(by_week.items())) or 'ninguno'}.",
        f"Incidencias abiertas: {report['mean_time_to_restore']['open']}.",
        "",
        f"_Generado el {report['generated_at']} por el workflow DORA._",
    ]
    with open(f"{args.out}.md", "w", encoding="utf-8") as fh:
        fh.write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
