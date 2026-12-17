# Blissful Abodes (DynamoDB Edition)

A Flask hotel booking web application powered by **Amazon DynamoDB** (`boto3`) with UUID string partition keys, Decimal conversion, automatic table creation, and seed data.

## 1. Setup

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

## 2. Choose Your DynamoDB Backend

### Option A: DynamoDB Local (Docker)
```bash
docker run -p 8000:8000 amazon/dynamodb-local
```
Then set in `.env`:
```env
DYNAMODB_ENDPOINT_URL=http://localhost:8000
AWS_ACCESS_KEY_ID=local
AWS_SECRET_ACCESS_KEY=local
```

### Option B: AWS DynamoDB
Leave `DYNAMODB_ENDPOINT_URL` blank and configure AWS credentials via `aws configure` or IAM role/environment variables.

## 3. Run

```bash
python app.py
```

Open `http://127.0.0.1:5000`.

- **Default Admin:** `admin@blissfulabodes.com` / `admin123`
- **Tables Created Automatically:** `blissful_abodes_users`, `blissful_abodes_rooms`, `blissful_abodes_bookings`, `blissful_abodes_payments`
