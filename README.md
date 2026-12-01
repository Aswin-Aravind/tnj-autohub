# T&J AutoHub — Car Wash & Detailing Studio Management Software

Full-stack operations, CRM, payroll, and analytics platform built for **T&J AutoHub** (Kappela Junction, Ayamkudy).

- **Backend**: Python 3.13 + Django 5.2 LTS + Django REST Framework + Swagger UI (`drf-spectacular`) + **MySQL 8.0**
- **Frontend**: React 19 + Vite + Tailwind CSS v4 (Responsive mobile-first UI in **Black, Yellow & White** studio theme)

---

## Key Features

1. **Plate-First Intake & Vehicle-Locked `5 + 1` Loyalty**
   - Instant vehicle autocomplete (`KL07...`), scratch/belongings sign-off, walkaround photos, and vehicle-size tiered pricing (`Hatchback`, `Sedan`, `Compact SUV`, `Full SUV / MUV`, `Luxury`).
   - Enforces the flyer loyalty rule: **5 paid washes = 6th base wash 100% FREE**, locked strictly to that registration number while add-ons bill normally.
2. **Live Bay Kanban, Detailing DAG & Final QC Gate**
   - Tracks `Checked In → In Bay → Final QC → Ready → Delivered`.
   - Blocks `Ready` / `Delivered` until supervisor QC sign-off and issues Ceramic/PPF warranty certificates automatically.
3. **Monthly Payroll & Capped Damage Rollover Engine**
   - Combines attendance, paid/unpaid leaves (LOP), job-card merit commissions, mid-month salary advances, and owner-approved damage deductions capped at **20% per month** with automatic multi-month balance rollover.
4. **Shop Cashbook, Price Estimates, Enquiries & Pickup/Drop**
   - Live Cash/UPI/Card balances combining job payments and shop expenses, lead CRM (`New → Contacted → Converted / Lost`), convertible price quotes, printable invoices, and door-to-door pickup/drop tracking.
5. **WhatsApp Automation & Executive Analytics**
   - Automated invoice, stamp pass, ready-for-pickup, and payslip messages, plus segmented bulk offer broadcasts (`ALL`, `LOYALTY_4_PLUS`, `CHURN_30_DAYS`, `DETAILING_CLIENTS`) with `STOP`/`START` opt-out compliance.

---

## Applied Data Structures & Algorithms (`backend/hub/dsa_engine.py`)

| Feature | Data Structure / Algorithm | Problem Solved |
| :--- | :--- | :--- |
| Instant Plate Autocomplete | **Trie (Prefix Tree)** | `O(L)` prefix matching across vehicle registrations without hitting the DB per keystroke |
| Bay & Equipment Dispatch | **Min-Heap (`heapq`)** | `O(log N)` earliest-available bay selection enforcing lift / IR-curing constraints |
| Detailing Stage Enforcement | **Directed Acyclic Graph (DAG)** | Prevents skipping critical prep steps (`Wash Decon → Clay → Polishing → Coating → IR Cure → QC`) |
| WhatsApp Broadcast Pacing | **FIFO `deque` + Sliding Window** | Throttles bulk promotional messages per minute to protect the WhatsApp Business number |

---

## Local Setup

### 1. Backend (Django + MySQL 8.0)
```powershell
cd backend
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# Edit backend/.env with your MySQL credentials (DB_NAME=tnj_autohub)
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py seed_hub
.\venv\Scripts\python.exe manage.py runserver
```
Swagger API Docs: `http://127.0.0.1:8000/api/docs/`

### 2. Frontend (React + Vite)
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` (or run `npm run build` so Django serves the React app directly at `http://127.0.0.1:8000/`).

### 3. Run Automated Tests
```powershell
cd backend
$env:DB_ENGINE="sqlite"
..\backend\venv\Scripts\python.exe manage.py test hub
```
