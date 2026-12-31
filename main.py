import os
import secrets
import time
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field

from agent import turn
from database import DAY, QUERY, db, init, read, save, seed
from knowledge import docs, encoder
from payments import cancel, execute_refund, resume
from rules import Execute, Strict, ToolError

init()
with db() as connection:
    unfinished = list(
        connection.execute("select s,aid from operations where result is null")
    )
for session_id, approval_id in unfinished:
    resume(session_id, approval_id)
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.exception_handler(ToolError)
async def conflict(request, error):
    return JSONResponse(
        {"detail": error.code + " · refresh and check the request again"}, 409
    )


@app.middleware("http")
async def protect(request, call_next):
    if request.method == "POST" and (
        request.headers.get("x-ops") != "1"
        or request.headers.get("sec-fetch-site", "same-origin") != "same-origin"
    ):
        return Response(status_code=403)
    if int(request.headers.get("content-length", "0")) > 8192:
        return Response(status_code=413)
    result = await call_next(request)
    result.headers["Cache-Control"] = "no-store"
    result.headers["X-Frame-Options"] = "DENY"
    result.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
    )
    return result


def session(request: Request):
    s = request.cookies.get("ops", "")
    with db() as c:
        if not c.execute("select 1 from sessions where s=?", (s,)).fetchone():
            raise HTTPException(401, "Session unavailable")
    return s


@app.get("/health")
def health():
    with db() as c:
        c.execute("select 1 from sessions limit 1")
    return {"ok": True}


@app.post("/api/start")
def start(response: Response, request: Request, fresh: bool = False):
    if not fresh:
        try:
            return snapshot(session(request))
        except HTTPException:
            pass
    s = secrets.token_urlsafe(32)
    with db(True) as c:
        # Keep the anonymous demo bounded, even on a small persistent volume.
        cutoff = time.time() - 86400 * 7
        old = c.execute(
            """select s from sessions where touched < ? and s not in
            (select s from operations where result is null or phase in ('unknown','review')) limit 5""",
            (cutoff,),
        ).fetchall()
        for row in old:
            c.execute(
                "delete from provider where reference in (select reference from refunds where s=?)",
                (row[0],),
            )
            for table in (
                "orders",
                "accounts",
                "shipments",
                "inspections",
                "refunds",
                "tickets",
                "operations",
                "sessions",
            ):
                c.execute("delete from " + table + " where s=?", (row[0],))
        if c.execute("select count(*) from sessions").fetchone()[0] >= 2000:
            raise HTTPException(503, "Demo at capacity")
        seed(c, s)
    response.set_cookie(
        "ops",
        s,
        httponly=True,
        samesite="strict",
        secure=os.getenv("SECURE_COOKIE") == "1",
    )
    return snapshot(s)


@app.get("/api/state")
def snapshot(s: str = Depends(session)):
    with db() as c:
        c.execute("BEGIN")
        state, _ = read(c, s)
        unfinished = c.execute(
            "select oid from operations where s=? and result is null", (s,)
        ).fetchone()
        state["interrupted"] = unfinished["oid"] if unfinished else None
        orders = [dict(row) for row in c.execute(QUERY + " order by o.oid", (s,))]
        tickets = c.execute("select count(*) from tickets where s=?", (s,)).fetchone()[
            0
        ]
    return dict(
        **state,
        orders=orders,
        docs=docs,
        tickets=tickets,
        day=str(DAY),
        retrieval="BM25 + LSA" if encoder else "BM25",
    )


class Message(Strict):
    text: str = Field(min_length=1, max_length=800, pattern=r"\S")


class Toggle(Strict):
    enabled: bool


@app.post("/api/chaos")
def chaos(x: Toggle, s: str = Depends(session)):
    with db(True) as c:
        state, _ = read(c, s)
        state["chaos"] = x.enabled
        save(c, s, state)
    return snapshot(s)


@app.post("/api/chat")
def chat(x: Message, s: str = Depends(session)):
    turn(s, x.text)
    return snapshot(s)


@app.post("/api/approve")
def approve(x: Execute, s: str = Depends(session)):
    outcome = execute_refund(s, x)
    return dict(**snapshot(s), outcome=outcome)


@app.post("/api/cancel")
def decline(x: Execute, s: str = Depends(session)):
    cancel(s, x)
    return snapshot(s)


if Path("dist").exists():
    app.mount("/", StaticFiles(directory="dist", html=True))
