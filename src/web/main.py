import json
import logging
import os
import sys
from datetime import datetime

import socketio
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from src.web.controllers.admin_controller import AdminController
from src.web.controllers.health_controller import HealthController
from src.web.controllers.transaction_controller import TransactionController
from src.web.models.transaction import TransactionRequest
from src.web.services.rate_limiter import RateLimiter
from src.worker.repositories.transaction_repository import TransactionRepository

# Добавление путей для импортов
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'data'))
sys.path.insert(0, os.path.dirname(__file__))

# Настройка логирования
# Configure logging
logging.basicConfig(
    level=logging.INFO,  # minimum log level to capture
    filename="app.log",  # file where logs will be written
    filemode="a",  # append mode ('w' to overwrite)
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)

# COLUMNS moved to AdminController.get_columns()

app = FastAPI(title="Финансовый Радар")

sio = socketio.AsyncServer(
    async_mode='asgi',
    cors_allowed_origins='*'
)
socket_app = socketio.ASGIApp(sio, app)

templates = Jinja2Templates(directory=os.path.join(os.path.dirname(__file__), "templates"))

data_source_type = os.environ.get('DATA_SOURCE', 'json')
transaction_repository = TransactionRepository()

# Initialize controllers
transaction_controller = TransactionController()
admin_controller = AdminController(templates)
health_controller = HealthController()
rate_limiter_service = RateLimiter()


# 🧩 Custom 422 → 400 validation handler
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return await transaction_controller.make_validation_error(request, exc)


# Limits rate of http request per user according to RateLimiter rules
@app.middleware("http")
async def rate_limiter(request: Request, call_next):
    return await rate_limiter_service.limit_rate(request, call_next)


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return await admin_controller.index(request)


@app.get("/transactions", response_class=HTMLResponse)
async def transactions(request: Request, tab: str = "all"):
    return await admin_controller.transactions_page(request, tab)


@app.get("/rules", response_class=HTMLResponse)
async def rules(request: Request, tab: str = "list", rule: str = "R-001"):
    return await admin_controller.rules_page(request, tab, rule)


@app.get("/logs", response_class=HTMLResponse)
async def logs(request: Request, tab: str = "events"):
    return await admin_controller.logs_page(request, tab)


@app.get("/stats", response_class=HTMLResponse)
async def stats(request: Request):
    return await admin_controller.stats_page(request)


@app.get("/generator", response_class=HTMLResponse)
async def generator(request: Request, tab: str = "manual"):
    return await admin_controller.generator_page(request, tab)


@app.get("/api/transactions")
async def api_transactions(
        tab: str = "all",
        cursor: str = "",
        limit: int = 50
):
    """Get transactions with cursor-based pagination"""
    return await transaction_controller.get_transactions(tab, cursor, limit)


@app.get("/api/transaction/{transaction_id}")
async def api_transaction_detail(transaction_id: str):
    return await transaction_controller.get_transaction_detail(transaction_id)


@app.get("/api/logs")
async def api_logs():
    return transaction_repository.get_audit_logs(count=100)


@app.get("/api/rules")
async def api_rules(tab: str = "list"):
    """
    Возвращает список правил в JSON, учитывая выбранную вкладку.
    """
    enabled_filter = None
    if tab == "enabled":
        enabled_filter = "true"
    elif tab == "disabled":
        enabled_filter = "false"

    rules_db = transaction_repository.get_all_rules(enabled_filter)
    return {"rules": rules_db}


@app.get("/api/rule/{rule_id}")
async def api_rule_detail(rule_id: str):
    """
    Возвращает правило по ID в JSON.
    """
    rule = transaction_repository.get_rule_by_id(rule_id)
    if rule:
        return rule
    return JSONResponse(status_code=404, content={"error": "Правило не найдено"})


@app.post("/api/rules/create")
async def create_rule(request: Request):
    data = await request.json()
    try:
        #rule_repo.create_rule(data)  # Implement this in your repository
        return JSONResponse({"success": True})
    except Exception as e:
        return JSONResponse({"success": False, "message": str(e)})


@app.patch("/api/fraud")
async def mark_fraud(request: Request):
    data = await request.json()
    transaction_id = data.get("transaction_id")
    transaction_repository.update_transaction_status(transaction_id, "ERROR")
    return {"message": f"Транзакция {transaction_id} отмечена как мошенническая."}


@app.patch("/api/not_fraud")
async def mark_not_fraud(request: Request):
    data = await request.json()
    transaction_id = data.get("transaction_id")
    transaction_repository.update_transaction_status(transaction_id, "OK")
    return {"message": f"Транзакция {transaction_id} отмечена как не мошенническая."}


@app.get("/api/scenarios", response_class=HTMLResponse)
async def api_scenarios(request: Request):
    scenarios = data_source.get_scenarios()
    return templates.TemplateResponse(
        "partials/scenarios.html",
        {"request": request, "scenarios": scenarios}
    )


@app.get("/api/audit-log")
async def api_audit_log(cursor: str = "", limit: int = 50):
    """
    Получить аудиторские логи с пагинацией по курсору
    """
    all_logs = transaction_repository.get_audit_logs(count=1000)

    if cursor:
        cursor_index = next(
            (i for i, log in enumerate(all_logs) if log['timestamp'] < cursor),
            len(all_logs)
        )
    else:
        cursor_index = 0

    page_logs = all_logs[cursor_index:cursor_index + limit]
    has_more = cursor_index + limit < len(all_logs)
    next_cursor = page_logs[-1]['timestamp'] if page_logs and has_more else None

    return {
        "logs": page_logs,
        "has_more": has_more,
        "next_cursor": next_cursor,
        "total_count": len(all_logs)
    }


@app.get("/api/refresh")
async def api_refresh():
    """Refresh data cache"""
    return await transaction_controller.refresh_cache()


@app.post("/transactions")
async def create_transaction(transaction: TransactionRequest):
    """Create a new transaction - publishes to RabbitMQ queue for processing"""
    return await transaction_controller.create_transaction(transaction)


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return await health_controller.health_check()


@app.get("/api/htmx/transactions/view", response_class=HTMLResponse)
async def htmx_transactions_view(request: Request, tab: str = "all"):
    """Return partial HTML for entire view"""
    status_filter = None
    if tab == "alerts":
        status_filter = "ALERT"
    elif tab == "errors":
        status_filter = "ERROR"

    transactions_data = transaction_repository.get_transactions(count=100, status_filter=status_filter)
    all_transactions = transaction_repository.get_transactions(count=10000, status_filter=status_filter)

    return templates.TemplateResponse(
        "partials/transactions_view.html",
        {
            "request": request,
            "view_type": tab,
            "columns": admin_controller.get_columns(),
            "transactions": transactions_data,
            "total_count": len(all_transactions),
            "showing_count": len(transactions_data),
            "last_update": datetime.now().strftime("%H:%M:%S")
        }
    )


@app.get("/api/htmx/transactions/table", response_class=HTMLResponse)
async def htmx_transactions_table(request: Request, tab: str = "all"):
    """Return partial HTML for transactions table (for refresh)"""
    status_filter = None
    if tab == "alerts":
        status_filter = "ALERT"
    elif tab == "errors":
        status_filter = "ERROR"

    transactions_data = transaction_repository.get_transactions(count=100, status_filter=status_filter)

    return templates.TemplateResponse(
        "partials/transactions_table.html",
        {
            "request": request,
            "columns": admin_controller.get_columns(),
            "transactions": transactions_data,
            "view_type": tab,
            "offset": 100
        }
    )


@app.get("/api/htmx/transactions/more", response_class=HTMLResponse)
async def htmx_transactions_more(request: Request, tab: str = "all", offset: int = 0):
    """Load more transactions for infinite scroll"""
    status_filter = None
    if tab == "alerts":
        status_filter = "ALERT"
    elif tab == "errors":
        status_filter = "ERROR"

    all_transactions = transaction_repository.get_transactions(count=10000, status_filter=status_filter)
    slice_tx = all_transactions[offset:offset + 100]
    has_more = offset + 100 < len(all_transactions)

    return templates.TemplateResponse(
        "partials/transactions_more.html",
        {
            "request": request,
            "columns": admin_controller.get_columns(),
            "transactions": slice_tx,
            "has_more": has_more,
            "next_offset": offset + 100 if has_more else offset,
            "view_type": tab
        }
    )


@app.get("/api/htmx/transactions/status", response_class=HTMLResponse)
async def htmx_transactions_status(request: Request, tab: str = "all"):
    """Return partial HTML for status bar"""
    status_filter = None
    if tab == "alerts":
        status_filter = "ALERT"
    elif tab == "errors":
        status_filter = "ERROR"

    all_transactions = transaction_repository.get_transactions(count=10000, status_filter=status_filter)

    return templates.TemplateResponse(
        "partials/transactions_status.html",
        {
            "request": request,
            "total_count": len(all_transactions),
            "showing_count": min(100, len(all_transactions)),
            "last_update": datetime.now().strftime("%H:%M:%S")
        }
    )


@app.get("/api/htmx/transaction/{transaction_id}/detail", response_class=HTMLResponse)
async def htmx_transaction_detail(request: Request, transaction_id: str):
    """Return partial HTML for transaction detail"""
    transaction = transaction_repository.get_transaction_by_id(transaction_id)

    return templates.TemplateResponse(
        "partials/transaction_detail.html",
        {
            "request": request,
            "transaction": transaction
        }
    )


async def connect(sid, environ):
    print(f'Client connected: {sid}')
    await sio.emit('connected', {'status': 'ok'}, room=sid)


@sio.event
async def disconnect(sid):
    print(f'Client disconnected: {sid}')


app = socket_app

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
