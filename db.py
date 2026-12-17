import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal
import boto3
from boto3.dynamodb.conditions import Attr
from botocore.exceptions import ClientError
from werkzeug.security import generate_password_hash
from config import Config

TABLE_PREFIX = Config.TABLE_PREFIX
USERS_TABLE = f"{TABLE_PREFIX}users"
ROOMS_TABLE = f"{TABLE_PREFIX}rooms"
BOOKINGS_TABLE = f"{TABLE_PREFIX}bookings"
PAYMENTS_TABLE = f"{TABLE_PREFIX}payments"


def get_dynamodb_resource():
    kwargs = {"region_name": Config.AWS_REGION}
    if Config.DYNAMODB_ENDPOINT_URL:
        kwargs["endpoint_url"] = Config.DYNAMODB_ENDPOINT_URL
        kwargs["aws_access_key_id"] = Config.AWS_ACCESS_KEY_ID
        kwargs["aws_secret_access_key"] = Config.AWS_SECRET_ACCESS_KEY
    return boto3.resource("dynamodb", **kwargs)


dynamodb = get_dynamodb_resource()


def _to_dynamo(value):
    """Convert Python floats to Decimal recursively for DynamoDB."""
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {k: _to_dynamo(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_to_dynamo(v) for v in value]
    return value


def _from_dynamo(value):
    """Convert DynamoDB Decimals back to float/int for Jinja & JSON."""
    if isinstance(value, Decimal):
        return int(value) if value % 1 == 0 else float(value)
    if isinstance(value, dict):
        return {k: _from_dynamo(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_from_dynamo(v) for v in value]
    return value


def _ensure_table(table_name: str):
    existing = [t.name for t in dynamodb.tables.all()]
    if table_name in existing:
        return dynamodb.Table(table_name)
    table = dynamodb.create_table(
        TableName=table_name,
        KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "id", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )
    table.wait_until_exists()
    return table


def _table(short_name: str):
    mapping = {
        "users": USERS_TABLE,
        "rooms": ROOMS_TABLE,
        "bookings": BOOKINGS_TABLE,
        "payments": PAYMENTS_TABLE,
    }
    return dynamodb.Table(mapping.get(short_name, f"{TABLE_PREFIX}{short_name}"))


def init_db():
    """Create DynamoDB tables if missing and seed default admin + sample rooms."""
    try:
        for tname in (USERS_TABLE, ROOMS_TABLE, BOOKINGS_TABLE, PAYMENTS_TABLE):
            _ensure_table(tname)

        if not fetch_one("users", {"email": "admin@blissfulabodes.com"}):
            insert_row("users", {
                "name": "Admin",
                "email": "admin@blissfulabodes.com",
                "password_hash": generate_password_hash("admin123"),
                "role": "admin",
                "created_at": datetime.now(timezone.utc).isoformat(),
            })

        if not fetch_all("rooms"):
            sample_rooms = [
                {
                    "name": "Deluxe King Suite",
                    "category": "Suite",
                    "price_per_night": 180.0,
                    "capacity": 2,
                    "description": "Spacious king suite with city view, lounge area, and rain shower.",
                    "amenities": "Wi-Fi, AC, Breakfast, Balcony",
                    "status": "available",
                },
                {
                    "name": "Oceanview Executive Room",
                    "category": "Executive",
                    "price_per_night": 240.0,
                    "capacity": 3,
                    "description": "Elevated coastal room featuring panoramic views and workspace.",
                    "amenities": "Wi-Fi, AC, Mini Bar, Ocean View",
                    "status": "available",
                },
                {
                    "name": "Family Garden Villa",
                    "category": "Villa",
                    "price_per_night": 350.0,
                    "capacity": 5,
                    "description": "Private villa surrounded by lush gardens, ideal for families.",
                    "amenities": "Wi-Fi, Kitchenette, Patio, Pool Access",
                    "status": "available",
                },
            ]
            for r in sample_rooms:
                insert_row("rooms", r)
    except ClientError as e:
        print(f"[DynamoDB init warning] {e}")


def fetch_all(table_name: str, filters: dict | None = None, order_by: str | None = None) -> list[dict]:
    table = _table(table_name)
    scan_kwargs = {}
    if filters:
        expr = None
        for col, val in filters.items():
            if val is None:
                continue
            cond = Attr(col).eq(_to_dynamo(val))
            expr = cond if expr is None else (expr & cond)
        if expr is not None:
            scan_kwargs["FilterExpression"] = expr

    resp = table.scan(**scan_kwargs)
    items = [_from_dynamo(i) for i in resp.get("Items", [])]
    while "LastEvaluatedKey" in resp:
        scan_kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]
        resp = table.scan(**scan_kwargs)
        items.extend(_from_dynamo(i) for i in resp.get("Items", []))

    if order_by:
        items.sort(key=lambda x: x.get(order_by, ""))
    return items


def fetch_one(table_name: str, filters: dict) -> dict | None:
    if set(filters.keys()) == {"id"}:
        resp = _table(table_name).get_item(Key={"id": str(filters["id"])})
        item = resp.get("Item")
        return _from_dynamo(item) if item else None
    rows = fetch_all(table_name, filters=filters)
    return rows[0] if rows else None


def insert_row(table_name: str, data: dict) -> str:
    table = _table(table_name)
    item = dict(data)
    item.setdefault("id", str(uuid.uuid4()))
    item["id"] = str(item["id"])
    table.put_item(Item=_to_dynamo(item))
    return item["id"]


def update_rows(table_name: str, filters: dict, data: dict) -> int:
    table = _table(table_name)
    rows = fetch_all(table_name, filters=filters)
    updated = 0
    for row in rows:
        expr_parts = []
        expr_names = {}
        expr_values = {}
        for idx, (k, v) in enumerate(data.items()):
            nk = f"#k{idx}"
            vk = f":v{idx}"
            expr_parts.append(f"{nk} = {vk}")
            expr_names[nk] = k
            expr_values[vk] = _to_dynamo(v)
        table.update_item(
            Key={"id": str(row["id"])},
            UpdateExpression="SET " + ", ".join(expr_parts),
            ExpressionAttributeNames=expr_names,
            ExpressionAttributeValues=expr_values,
        )
        updated += 1
    return updated


def delete_rows(table_name: str, filters: dict) -> int:
    table = _table(table_name)
    rows = fetch_all(table_name, filters=filters)
    for row in rows:
        table.delete_item(Key={"id": str(row["id"])})
    return len(rows)


def is_room_available(room_id: str, check_in: str, check_out: str) -> bool:
    bookings = fetch_all("bookings", {"room_id": str(room_id)})
    for b in bookings:
        if b.get("status") not in ("pending", "confirmed"):
            continue
        b_in = b.get("check_in", "")
        b_out = b.get("check_out", "")
        # Overlap check: (existing_start < requested_end) and (existing_end > requested_start)
        if b_in < check_out and b_out > check_in:
            return False
    return True
