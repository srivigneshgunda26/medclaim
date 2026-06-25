import os
import sqlite3
import json
import uuid
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, send_from_directory
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv

# Import our custom Gemini analyzer
import gemini_analyzer

# Load environment variables
load_dotenv(override=True)

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "mediclaim_ai_secret_key_12345")

# Folders
UPLOAD_FOLDER = os.path.join(app.root_path, 'uploads')
REPORTS_FOLDER = os.path.join(app.root_path, 'reports')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(REPORTS_FOLDER, exist_ok=True)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['REPORTS_FOLDER'] = REPORTS_FOLDER
app.config['ALLOWED_EXTENSIONS'] = {'pdf', 'png', 'jpg', 'jpeg'}

DB_PATH = os.path.join(app.root_path, 'database.db')

# --- DATABASE HELPERS ---
def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initializes the database schema and seeds initial data."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Create Users Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL
    )
    ''')
    
    # Create Claims Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS claims (
        claim_id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_name TEXT,
        hospital TEXT,
        amount REAL,
        date TEXT,
        status TEXT,
        fraud_score INTEGER,
        treatment TEXT,
        file_path TEXT,
        raw_extracted_data TEXT,
        created_at TEXT,
        user_id INTEGER,
        FOREIGN KEY (user_id) REFERENCES users (user_id)
    )
    ''')
    
    # Create Fraud Analysis Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS fraud_analysis (
        analysis_id INTEGER PRIMARY KEY AUTOINCREMENT,
        claim_id INTEGER UNIQUE,
        duplicate_check TEXT,
        cost_check TEXT,
        necessity_check TEXT,
        recommendation TEXT,
        issues_found TEXT,
        ai_reason TEXT,
        historical_warnings TEXT,
        FOREIGN KEY (claim_id) REFERENCES claims (claim_id) ON DELETE CASCADE
    )
    ''')
    
    # Create Chat History Table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS chat_history (
        chat_id INTEGER PRIMARY KEY AUTOINCREMENT,
        claim_id INTEGER,
        role TEXT,
        content TEXT,
        created_at TEXT,
        FOREIGN KEY (claim_id) REFERENCES claims (claim_id) ON DELETE CASCADE
    )
    ''')

    # Seed Admin and Claims if DB is brand new
    cursor.execute("SELECT count(*) FROM users")
    if cursor.fetchone()[0] == 0:
        # Insert admin/officer
        admin_pass = generate_password_hash("admin123")
        investigator_pass = generate_password_hash("investigator123")
        cursor.execute("INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)",
                       ("Amit Sharma", "admin@mediclaim.ai", admin_pass, "admin"))
        cursor.execute("INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)",
                       ("Rohit Patel", "investigator@mediclaim.ai", investigator_pass, "investigator"))
        
        # Seed Mock Claims (Disabled to start with an empty claims history)
        # seed_mock_claims(cursor)
        
    conn.commit()
    conn.close()

def seed_mock_claims(cursor):
    """Inserts mock claims into the database for demonstration."""
    mock_claims = [
        {
            "patient_name": "Rajesh Mehta",
            "hospital": "Fortis Escorts Hospital",
            "amount": 260000.0,
            "date": "2026-05-12",
            "status": "Approved",
            "fraud_score": 12,
            "treatment": "Heart Surgery",
            "file_path": "uploads/mock_claim_1.pdf",
            "created_at": "2026-05-15 10:30:00",
            "user_id": 1,
            "extracted": {
                "patient_name": "Rajesh Mehta",
                "hospital_name": "Fortis Escorts Hospital",
                "treatment_name": "Heart Surgery",
                "admission_date": "2026-05-10",
                "discharge_date": "2026-05-12",
                "doctor_name": "Dr. Sandeep Kapoor",
                "medicine_details": "Clopidogrel, Aspirin, Atorvastatin",
                "room_charges": 20000.0,
                "lab_charges": 15000.0,
                "total_amount": 260000.0,
                "billing_items": [
                    {"item": "ICU Room rent (2 days)", "charge": 10000.0, "quantity": 2},
                    {"item": "Heart Angioplasty Procedure", "charge": 200000.0, "quantity": 1},
                    {"item": "Coronary Stent (Cobalt Chromium)", "charge": 25000.0, "quantity": 1},
                    {"item": "Medicines & Consumables", "charge": 15000.0, "quantity": 1}
                ]
            },
            "analysis": {
                "duplicate_billing": "Duplicate Found: NO. Reason: No duplicate items identified.",
                "cost_check": "Average Cost: ₹2,50,000. Claim Amount: ₹2,60,000. Risk: Low.",
                "necessity_check": "Suspicious: NO. Reason: Angioplasty is medically justified for critical heart blockage.",
                "recommendation": "APPROVE",
                "issues_found": json.dumps(["No significant anomalies found."]),
                "ai_reason": "The charges and procedure are standard for Coronary Angioplasty. Claim amount falls well within expected range.",
                "historical_warnings": "No similar prior claims in the last 6 months."
            }
        },
        {
            "patient_name": "Sunita Rao",
            "hospital": "LifeCare Hospital & Diagnostic Center",
            "amount": 180000.0,
            "date": "2026-06-01",
            "status": "Review Required",
            "fraud_score": 68,
            "treatment": "Fever Treatment / Malaria",
            "file_path": "uploads/mock_claim_2.pdf",
            "created_at": "2026-06-02 14:15:00",
            "user_id": 2,
            "extracted": {
                "patient_name": "Sunita Rao",
                "hospital_name": "LifeCare Hospital & Diagnostic Center",
                "treatment_name": "Fever Treatment / Malaria",
                "admission_date": "2026-05-30",
                "discharge_date": "2026-06-01",
                "doctor_name": "Dr. Vikas Goyal",
                "medicine_details": "Paracetamol IV, Artesunate, Multivitamins, Pantoprazole",
                "room_charges": 40000.0,
                "lab_charges": 35000.0,
                "total_amount": 180000.0,
                "billing_items": [
                    {"item": "Deluxe Private Room (2 nights)", "charge": 20000.0, "quantity": 2},
                    {"item": "Full Body MRI Scan", "charge": 25000.0, "quantity": 1},
                    {"item": "Full Body CT Scan", "charge": 15000.0, "quantity": 1},
                    {"item": "IV Antibiotics & Antimalarials", "charge": 60000.0, "quantity": 1},
                    {"item": "Lab Investigation Panel (CBC, LFT, KFT)", "charge": 10000.0, "quantity": 1},
                    {"item": "Lab Investigation Panel (CBC, LFT, KFT) - Repeat", "charge": 10000.0, "quantity": 1},
                    {"item": "Doctor Consultation Charges", "charge": 20000.0, "quantity": 1}
                ]
            },
            "analysis": {
                "duplicate_billing": "Duplicate Found: YES. Reason: Lab Investigation Panel (CBC, LFT, KFT) charged twice on the same day.",
                "cost_check": "Average Cost: ₹15,000. Claim Amount: ₹1,80,000. Risk: Critical.",
                "necessity_check": "Suspicious: YES. Reason: MRI and CT Scans are clinically unnecessary for simple fever/malaria without neuro signs.",
                "recommendation": "REVIEW REQUIRED",
                "issues_found": json.dumps([
                    "Duplicate Lab Investigation Panel charged.",
                    "Unnecessary CT Scan & MRI Scan for simple fever diagnosis.",
                    "Extremely high IV medications and room charges (₹20,000/night) for mild viral fever."
                ]),
                "ai_reason": "Total amount is 12x higher than average standard cost for fever. Unrelated advanced imaging tests and duplicate labs detected.",
                "historical_warnings": "Notice: Patient has another claims file pending at Apollo 30 days ago."
            }
        },
        {
            "patient_name": "Priya Sharma",
            "hospital": "City Care Clinic",
            "amount": 75000.0,
            "date": "2026-06-10",
            "status": "Approved",
            "fraud_score": 15,
            "treatment": "Appendectomy",
            "file_path": "uploads/mock_claim_3.pdf",
            "created_at": "2026-06-12 09:00:00",
            "user_id": 1,
            "extracted": {
                "patient_name": "Priya Sharma",
                "hospital_name": "City Care Clinic",
                "treatment_name": "Appendectomy",
                "admission_date": "2026-06-08",
                "discharge_date": "2026-06-10",
                "doctor_name": "Dr. R. K. Sen",
                "medicine_details": "Ibuprofen, Cefotaxime, Pantoprazole",
                "room_charges": 12000.0,
                "lab_charges": 8000.0,
                "total_amount": 75000.0,
                "billing_items": [
                    {"item": "Semi-Private Room rent (2 nights)", "charge": 6000.0, "quantity": 2},
                    {"item": "Laparoscopic Appendectomy Surgery", "charge": 45000.0, "quantity": 1},
                    {"item": "Laboratory & Ultrasound Abdomen", "charge": 8000.0, "quantity": 1},
                    {"item": "Post-op Medicines", "charge": 10000.0, "quantity": 1}
                ]
            },
            "analysis": {
                "duplicate_billing": "Duplicate Found: NO. Reason: Items are unique and reasonable.",
                "cost_check": "Average Cost: ₹50,000. Range: ₹35,000 - ₹80,000. Risk: Low.",
                "necessity_check": "Suspicious: NO. Reason: Ultrasound abdomen and appendectomy are standard protocols.",
                "recommendation": "APPROVE",
                "issues_found": json.dumps(["No issues found."]),
                "ai_reason": "Claim is fully consistent with medical standards and reasonable cost range.",
                "historical_warnings": "No historical warnings."
            }
        },
        {
            "patient_name": "Mohammad Khan",
            "hospital": "Metro Hospital Group",
            "amount": 95000.0,
            "date": "2026-06-14",
            "status": "Rejected",
            "fraud_score": 94,
            "treatment": "Cataract Surgery",
            "file_path": "uploads/mock_claim_4.pdf",
            "created_at": "2026-06-15 11:20:00",
            "user_id": 2,
            "extracted": {
                "patient_name": "Mohammad Khan",
                "hospital_name": "Metro Hospital Group",
                "treatment_name": "Cataract Surgery",
                "admission_date": "2026-06-14",
                "discharge_date": "2026-06-14",
                "doctor_name": "Dr. Shruti Goel",
                "medicine_details": "Eye drops, Moxifloxacin, Carboxymethylcellulose",
                "room_charges": 15000.0,
                "lab_charges": 20000.0,
                "total_amount": 95000.0,
                "billing_items": [
                    {"item": "Daycare Room Charge (4 hours)", "charge": 15000.0, "quantity": 1},
                    {"item": "Cataract Surgery - Left Eye (Phaco + IOL)", "charge": 30000.0, "quantity": 1},
                    {"item": "Cataract Surgery - Left Eye (Phaco + IOL) Duplicate", "charge": 30000.0, "quantity": 1},
                    {"item": "Cardiac Screening Panel (Unnecessary)", "charge": 20000.0, "quantity": 1}
                ]
            },
            "analysis": {
                "duplicate_billing": "Duplicate Found: YES. Reason: Billed Cataract Surgery - Left Eye twice on the same invoice.",
                "cost_check": "Average Cost: ₹30,000. Claim Amount: ₹95,000. Risk: Critical.",
                "necessity_check": "Suspicious: YES. Reason: Extensive Cardiac Screening Panel is unnecessary for a simple day-care Cataract Surgery under local anesthesia.",
                "recommendation": "REJECT",
                "issues_found": json.dumps([
                    "Duplicate Cataract Surgery Procedure charged (₹30,000 twice).",
                    "Unnecessary day-care room rent of ₹15,000 for a 4-hour procedure.",
                    "Unnecessary cardiac screening panel (₹20,000) for local anesthesia daycare procedure."
                ]),
                "ai_reason": "Obvious duplicate billing of the primary surgery fee combined with clinical padding of lab tests and room rent.",
                "historical_warnings": "Alert: Similar claim submitted by same doctor for a different patient last week was also flagged."
            }
        }
    ]
    
    for c in mock_claims:
        cursor.execute("""
            INSERT INTO claims (patient_name, hospital, amount, date, status, fraud_score, treatment, file_path, raw_extracted_data, created_at, user_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (c["patient_name"], c["hospital"], c["amount"], c["date"], c["status"], c["fraud_score"], c["treatment"], c["file_path"], json.dumps(c["extracted"]), c["created_at"], c["user_id"]))
        
        claim_id = cursor.lastrowid
        
        cursor.execute("""
            INSERT INTO fraud_analysis (claim_id, duplicate_check, cost_check, necessity_check, recommendation, issues_found, ai_reason, historical_warnings)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (claim_id, c["analysis"]["duplicate_billing"], c["analysis"]["cost_check"], c["analysis"]["necessity_check"], c["analysis"]["recommendation"], c["analysis"]["issues_found"], c["analysis"]["ai_reason"], c["analysis"]["historical_warnings"]))

# Helper to check file extension
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

# --- DECORATORS ---
def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash("Please log in to access this page.", "warning")
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# --- ROUTES ---

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        conn = get_db_connection()
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        conn.close()
        
        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['user_id']
            session['user_name'] = user['name']
            session['user_email'] = user['email']
            session['user_role'] = user['role']
            flash(f"Welcome back, {user['name']}!", "success")
            return redirect(url_for('dashboard'))
        else:
            flash("Invalid email or password.", "danger")
            
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        password = request.form.get('password')
        role = request.form.get('role')
        
        if not name or not email or not password or not role:
            flash("All fields are required.", "danger")
            return redirect(url_for('register'))
            
        conn = get_db_connection()
        existing = conn.execute("SELECT email FROM users WHERE email = ?", (email,)).fetchone()
        
        if existing:
            conn.close()
            flash("Email already registered.", "danger")
            return redirect(url_for('register'))
            
        hashed_pass = generate_password_hash(password)
        conn.execute("INSERT INTO users (name, email, password, role) VALUES (?, ?, ?, ?)",
                     (name, email, hashed_pass, role))
        conn.commit()
        conn.close()
        
        flash("Registration successful! Please log in.", "success")
        return redirect(url_for('login'))
        
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for('login'))

@app.route('/dashboard')
@login_required
def dashboard():
    conn = get_db_connection()
    # Stats
    total_claims = conn.execute("SELECT count(*) FROM claims").fetchone()[0]
    approved_claims = conn.execute("SELECT count(*) FROM claims WHERE status = 'Approved'").fetchone()[0]
    rejected_claims = conn.execute("SELECT count(*) FROM claims WHERE status = 'Rejected'").fetchone()[0]
    suspicious_claims = conn.execute("SELECT count(*) FROM claims WHERE status = 'Review Required'").fetchone()[0]
    avg_fraud_prob = conn.execute("SELECT avg(fraud_score) FROM claims").fetchone()[0] or 0
    
    # Recent Claim Activity
    recent_claims = conn.execute("""
        SELECT c.*, u.name as officer_name 
        FROM claims c 
        LEFT JOIN users u ON c.user_id = u.user_id 
        ORDER BY c.created_at DESC 
        LIMIT 5
    """).fetchall()
    
    # Data for Charts (Claims by Month, Fraud Distribution, and Treatment Types)
    monthly_data = conn.execute("""
        SELECT strftime('%Y-%m', created_at) as month, count(*) as count, sum(amount) as total
        FROM claims 
        GROUP BY month 
        ORDER BY month ASC 
        LIMIT 6
    """).fetchall()
    
    # Format monthly data
    months = [row['month'] for row in monthly_data]
    claims_counts = [row['count'] for row in monthly_data]
    claims_amounts = [row['total'] for row in monthly_data]
    
    # Treatment distribution
    treatment_data = conn.execute("""
        SELECT treatment, count(*) as count 
        FROM claims 
        GROUP BY treatment 
        ORDER BY count DESC
    """).fetchall()
    
    treatments = [row['treatment'] for row in treatment_data]
    treatment_counts = [row['count'] for row in treatment_data]
    
    conn.close()
    
    # Settings/Config Key Checker
    api_configured = bool(session.get('custom_api_key') or os.environ.get('GEMINI_API_KEY'))
    
    return render_template('dashboard.html', 
                           total_claims=total_claims,
                           approved_claims=approved_claims,
                           rejected_claims=rejected_claims,
                           suspicious_claims=suspicious_claims,
                           avg_fraud_prob=round(avg_fraud_prob, 1),
                           recent_claims=recent_claims,
                           months=months,
                           claims_counts=claims_counts,
                           claims_amounts=claims_amounts,
                           treatments=treatments,
                           treatment_counts=treatment_counts,
                           api_configured=api_configured)

@app.route('/upload', methods=['GET', 'POST'])
@login_required
def upload():
    api_key = session.get('custom_api_key') or os.environ.get('GEMINI_API_KEY')
    
    if request.method == 'POST':
        # check if the post request has the file part
        if 'file' not in request.files:
            flash('No file part', 'danger')
            return redirect(request.url)
        file = request.files['file']
        if file.filename == '':
            flash('No selected file', 'danger')
            return redirect(request.url)
            
        if file and allowed_file(file.filename):
            ext = file.filename.rsplit('.', 1)[1].lower()
            filename = f"{uuid.uuid4().hex}.{ext}"
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            
            # Save file path relative to root/static-accessible
            relative_path = os.path.join('uploads', filename)
            
            # 1. Fraud Pattern Learning - Get claim history context first
            conn = get_db_connection()
            history_rows = conn.execute("SELECT patient_name, hospital, amount, date, status, fraud_score, treatment FROM claims").fetchall()
            history_data = [dict(r) for r in history_rows]
            
            # 2. Parse and Analyze Claim Data in a single call
            flash("Extracting invoice details and auditing claim for anomalies...", "info")
            combined_data = gemini_analyzer.process_and_analyze_claim(
                filepath, 
                ext, 
                history_data,
                api_key=api_key,
                original_filename=file.filename
            )
            
            extracted_data = combined_data.get("extraction", {})
            analysis_results = combined_data.get("analysis", {})
            
            # Check if document is a valid medical record
            if not extracted_data.get("is_medical_document", True):
                conn.close()
                flash(extracted_data.get("error_message", "Uploaded document is not recognized as a valid medical invoice or clinical record."), "danger")
                try:
                    os.remove(filepath)
                except Exception:
                    pass
                return redirect(url_for('upload'))
            
            # 3. Insert into SQLite Claims & Fraud Analysis Tables
            patient_name = extracted_data.get("patient_name", "Unknown")
            hospital = extracted_data.get("hospital_name", "Unknown")
            amount = extracted_data.get("total_amount", 0.0)
            treatment = extracted_data.get("treatment_name", "Unknown")
            date_str = extracted_data.get("admission_date") or datetime.now().strftime("%Y-%m-%d")
            fraud_score = analysis_results.get("fraud_probability", 10)
            
            # Map recommendation to claim status
            rec_status = analysis_results.get("recommendation", "REVIEW REQUIRED")
            if rec_status == "APPROVE":
                claim_status = "Approved"
            elif rec_status == "REJECT":
                claim_status = "Rejected"
            else:
                claim_status = "Review Required"

            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO claims (patient_name, hospital, amount, date, status, fraud_score, treatment, file_path, raw_extracted_data, created_at, user_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (patient_name, hospital, amount, date_str, claim_status, fraud_score, treatment, relative_path, json.dumps(extracted_data), datetime.now().strftime("%Y-%m-%d %H:%M:%S"), session['user_id']))
            
            claim_id = cursor.lastrowid
            
            # Insert Fraud Analysis details
            dup_check = f"Duplicate Found: {'YES' if analysis_results.get('duplicate_billing', {}).get('detected') else 'NO'}. Reason: {analysis_results.get('duplicate_billing', {}).get('reason')}"
            
            cost_details = analysis_results.get('cost_comparison', {})
            cost_check = f"Average Cost: ₹{cost_details.get('average_cost', 0):,.2f}. Claim Amount: ₹{cost_details.get('claim_cost', amount):,.2f}. Risk: {cost_details.get('risk', 'Low')}."
            
            necessity_check = f"Suspicious: {'YES' if analysis_results.get('medical_necessity', {}).get('suspicious') else 'NO'}. Reason: {analysis_results.get('medical_necessity', {}).get('reason')}"
            
            issues = json.dumps(analysis_results.get("issues_found", ["No significant anomalies identified."]))
            ai_reason = analysis_results.get("ai_explanation", "")
            hist_warnings = analysis_results.get("fraud_patterns", {}).get("reason", "No historical patterns flagged.")
            
            cursor.execute("""
                INSERT INTO fraud_analysis (claim_id, duplicate_check, cost_check, necessity_check, recommendation, issues_found, ai_reason, historical_warnings)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (claim_id, dup_check, cost_check, necessity_check, rec_status, issues, ai_reason, hist_warnings))
            
            conn.commit()
            conn.close()
            
            flash("Claim processed and analyzed successfully!", "success")
            return redirect(url_for('analysis_detail', claim_id=claim_id))
        else:
            flash("Invalid file format. Only PDF, PNG, JPG, and JPEG files are supported.", "danger")
            return redirect(url_for('upload'))
            
    return render_template('upload.html')

@app.route('/analysis/<int:claim_id>')
@login_required
def analysis_detail(claim_id):
    conn = get_db_connection()
    claim = conn.execute("SELECT * FROM claims WHERE claim_id = ?", (claim_id,)).fetchone()
    
    if not claim:
        conn.close()
        flash("Claim not found.", "danger")
        return redirect(url_for('dashboard'))
        
    analysis = conn.execute("SELECT * FROM fraud_analysis WHERE claim_id = ?", (claim_id,)).fetchone()
    conn.close()
    
    # Parse JSON variables for template render
    extracted_data = json.loads(claim['raw_extracted_data']) if claim['raw_extracted_data'] else {}
    issues_list = json.loads(analysis['issues_found']) if (analysis and analysis['issues_found']) else []
    
    # Check API availability
    api_configured = bool(session.get('custom_api_key') or os.environ.get('GEMINI_API_KEY'))
    
    return render_template('analysis.html', 
                           claim=claim, 
                           analysis=analysis, 
                           extracted=extracted_data, 
                           issues=issues_list,
                           api_configured=api_configured)

@app.route('/chatbot', methods=['GET'])
@app.route('/chatbot/<int:claim_id>', methods=['GET'])
@login_required
def chatbot(claim_id=None):
    conn = get_db_connection()
    claims = conn.execute("SELECT claim_id, patient_name, treatment, amount FROM claims ORDER BY created_at DESC").fetchall()
    
    active_claim = None
    active_analysis = None
    if claim_id:
        active_claim = conn.execute("SELECT * FROM claims WHERE claim_id = ?", (claim_id,)).fetchone()
        if active_claim:
            active_analysis = conn.execute("SELECT * FROM fraud_analysis WHERE claim_id = ?", (claim_id,)).fetchone()
            
    conn.close()
    
    # Retrieve chat history from session or DB
    history = session.get(f'chat_history_{claim_id or "general"}', [])
    
    return render_template('chatbot.html', 
                           claims=claims, 
                           active_claim=active_claim,
                           active_analysis=active_analysis,
                           history=history)

@app.route('/api/chat', methods=['POST'])
@login_required
def api_chat():
    api_key = session.get('custom_api_key') or os.environ.get('GEMINI_API_KEY')
    data = request.json
    claim_id = data.get('claim_id')
    user_message = data.get('message')
    
    if not user_message:
        return jsonify({"error": "Message is required"}), 400
        
    # Get claim context
    claim_data = {}
    analysis_data = {}
    
    if claim_id:
        conn = get_db_connection()
        c_row = conn.execute("SELECT * FROM claims WHERE claim_id = ?", (claim_id,)).fetchone()
        a_row = conn.execute("SELECT * FROM fraud_analysis WHERE claim_id = ?", (claim_id,)).fetchone()
        conn.close()
        
        if c_row:
            claim_data = {
                "patient_name": c_row["patient_name"],
                "hospital": c_row["hospital"],
                "amount": c_row["amount"],
                "date": c_row["date"],
                "treatment": c_row["treatment"]
            }
        if a_row:
            analysis_data = {
                "duplicate_check": a_row["duplicate_check"],
                "cost_check": a_row["cost_check"],
                "necessity_check": a_row["necessity_check"],
                "recommendation": a_row["recommendation"],
                "issues_found": a_row["issues_found"],
                "ai_reason": a_row["ai_reason"],
                "historical_warnings": a_row["historical_warnings"]
            }
            
    # Retrieve history
    history_key = f'chat_history_{claim_id or "general"}'
    chat_history = session.get(history_key, [])
    
    # Call Gemini chatbot helper
    response_text = gemini_analyzer.claim_chatbot_response(
        claim_data, 
        analysis_data, 
        chat_history, 
        user_message,
        api_key=api_key
    )
    
    # Save chat history in session
    chat_history.append({"role": "user", "content": user_message})
    chat_history.append({"role": "model", "content": response_text})
    session[history_key] = chat_history
    session.modified = True
    
    return jsonify({
        "response": response_text
    })

@app.route('/api/chat/clear/<int:claim_id>', methods=['POST'])
@login_required
def clear_chat(claim_id):
    history_key = f'chat_history_{claim_id}'
    session[history_key] = []
    session.modified = True
    return jsonify({"success": True})

@app.route('/history')
@login_required
def history():
    search = request.args.get('search', '')
    status_filter = request.args.get('status', '')
    risk_filter = request.args.get('risk', '')
    
    query = "SELECT c.*, u.name as officer_name FROM claims c LEFT JOIN users u ON c.user_id = u.user_id WHERE 1=1"
    params = []
    
    if search:
        query += " AND (c.patient_name LIKE ? OR c.hospital LIKE ? OR c.treatment LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%", f"%{search}%"])
        
    if status_filter:
        query += " AND c.status = ?"
        params.append(status_filter)
        
    if risk_filter:
        if risk_filter == 'High':
            query += " AND c.fraud_score >= 70"
        elif risk_filter == 'Medium':
            query += " AND c.fraud_score >= 35 AND c.fraud_score < 70"
        else:
            query += " AND c.fraud_score < 35"
            
    query += " ORDER BY c.created_at DESC"
    
    conn = get_db_connection()
    claims = conn.execute(query, params).fetchall()
    conn.close()
    
    return render_template('history.html', claims=claims, search=search, status_filter=status_filter, risk_filter=risk_filter)

@app.route('/reports')
@login_required
def reports():
    conn = get_db_connection()
    claims = conn.execute("""
        SELECT c.*, a.recommendation, a.ai_reason 
        FROM claims c 
        JOIN fraud_analysis a ON c.claim_id = a.claim_id
        ORDER BY c.created_at DESC
    """).fetchall()
    conn.close()
    return render_template('reports.html', claims=claims)

@app.route('/reports/download/<int:claim_id>')
@login_required
def download_report(claim_id):
    conn = get_db_connection()
    claim = conn.execute("SELECT * FROM claims WHERE claim_id = ?", (claim_id,)).fetchone()
    analysis = conn.execute("SELECT * FROM fraud_analysis WHERE claim_id = ?", (claim_id,)).fetchone()
    conn.close()
    
    if not claim or not analysis:
        flash("Claim report data not found.", "danger")
        return redirect(url_for('reports'))
        
    # Generate PDF report using reportlab
    pdf_filename = f"mediclaim_report_{claim_id}.pdf"
    pdf_filepath = os.path.join(app.config['REPORTS_FOLDER'], pdf_filename)
    
    generate_pdf_file(claim, analysis, pdf_filepath)
    
    return send_from_directory(app.config['REPORTS_FOLDER'], pdf_filename, as_attachment=True)

@app.route('/settings')
@login_required
def settings():
    return render_template('settings.html')



# Serve uploaded files securely (images/PDFs) for previews
@app.route('/uploads/<filename>')
@login_required
def serve_upload(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# --- REPORTLAB PDF GENERATOR HELPERS ---
def generate_pdf_file(claim, analysis, filepath):
    """
    Builds a professional PDF claim report using ReportLab.
    """
    from reportlab.lib.pagesizes import letter
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    
    doc = SimpleDocTemplate(filepath, pagesize=letter, rightMargin=36, leftMargin=36, topMargin=36, bottomMargin=36)
    story = []
    
    styles = getSampleStyleSheet()
    
    # Custom Styles
    title_style = ParagraphStyle(
        name='DocTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=24,
        leading=28,
        textColor=colors.HexColor('#0d6efd'), # BootStrap Blue
        spaceAfter=15
    )
    
    h2_style = ParagraphStyle(
        name='SectionHeader',
        parent=styles['Heading2'],
        fontName='Helvetica-Bold',
        fontSize=14,
        leading=18,
        textColor=colors.HexColor('#1e293b'),
        spaceBefore=12,
        spaceAfter=6
    )
    
    body_style = ParagraphStyle(
        name='DocBody',
        parent=styles['BodyText'],
        fontName='Helvetica',
        fontSize=10,
        leading=14,
        textColor=colors.HexColor('#475569')
    )
    
    bold_label_style = ParagraphStyle(
        name='BoldLabel',
        parent=body_style,
        fontName='Helvetica-Bold',
        textColor=colors.HexColor('#1e293b')
    )

    # Document Header
    story.append(Paragraph("MediClaim AI Investigation Report", title_style))
    story.append(Paragraph(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", body_style))
    story.append(Spacer(1, 15))
    
    # Overview Panel
    # Determine Status Color
    status = claim['status']
    status_bg = '#d1e7dd'
    status_fg = '#0f5132'
    if status == 'Rejected':
        status_bg = '#f8d7da'
        status_fg = '#842029'
    elif status == 'Review Required':
        status_bg = '#fff3cd'
        status_fg = '#664d03'

    score_color = '#0f5132'
    if claim['fraud_score'] >= 70:
        score_color = '#842029'
    elif claim['fraud_score'] >= 35:
        score_color = '#664d03'
        
    summary_data = [
        [Paragraph("Claim ID", bold_label_style), Paragraph(str(claim['claim_id']), body_style),
         Paragraph("Fraud Prob. Score", bold_label_style), Paragraph(f"<font color='{score_color}'><b>{claim['fraud_score']}%</b></font>", body_style)],
        [Paragraph("Patient Name", bold_label_style), Paragraph(claim['patient_name'], body_style),
         Paragraph("Audit Recommendation", bold_label_style), Paragraph(f"<font color='{status_fg}'><b>{analysis['recommendation']}</b></font>", body_style)],
        [Paragraph("Hospital", bold_label_style), Paragraph(claim['hospital'], body_style),
         Paragraph("Total Billed", bold_label_style), Paragraph(f"₹{claim['amount']:,.2f}", body_style)],
        [Paragraph("Treatment", bold_label_style), Paragraph(claim['treatment'], body_style),
         Paragraph("Date of Claim", bold_label_style), Paragraph(claim['date'], body_style)]
    ]
    
    summary_table = Table(summary_data, colWidths=[100, 160, 120, 140])
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor('#f8fafc')),
        ('BOX', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#e2e8f0')),
        ('VALIGN', (0,0), (-1,-1), 'MIDDLE'),
        ('BOTTOMPADDING', (0,0), (-1,-1), 8),
        ('TOPPADDING', (0,0), (-1,-1), 8),
        ('LEFTPADDING', (0,0), (-1,-1), 8),
        ('RIGHTPADDING', (0,0), (-1,-1), 8),
    ]))
    story.append(summary_table)
    story.append(Spacer(1, 15))
    
    # 2. Billing Items Table
    story.append(Paragraph("Extracted Billing Details", h2_style))
    items_data = [[Paragraph("<b>Billing Item</b>", bold_label_style), Paragraph("<b>Unit Price</b>", bold_label_style), Paragraph("<b>Qty</b>", bold_label_style), Paragraph("<b>Total</b>", bold_label_style)]]
    
    extracted_json = json.loads(claim['raw_extracted_data']) if claim['raw_extracted_data'] else {}
    billing_items = extracted_json.get("billing_items", [])
    
    for item in billing_items:
        items_data.append([
            Paragraph(item.get("item", "N/A"), body_style),
            Paragraph(f"₹{item.get('charge', 0):,.2f}", body_style),
            Paragraph(str(item.get('quantity', 1)), body_style),
            Paragraph(f"₹{(item.get('charge', 0) * item.get('quantity', 1)):,.2f}", body_style),
        ])
        
    items_table = Table(items_data, colWidths=[240, 100, 60, 120])
    items_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor('#f1f5f9')),
        ('BOTTOMPADDING', (0,0), (-1,-1), 6),
        ('TOPPADDING', (0,0), (-1,-1), 6),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#e2e8f0')),
    ]))
    story.append(items_table)
    story.append(Spacer(1, 15))
    
    # 3. Investigation Analysis
    story.append(Paragraph("AI Claims Investigation Results", h2_style))
    
    audit_data = [
        [Paragraph("Duplicate Billing Detection", bold_label_style), Paragraph(analysis['duplicate_check'], body_style)],
        [Paragraph("Treatment Cost Comparison", bold_label_style), Paragraph(analysis['cost_check'], body_style)],
        [Paragraph("Medical Necessity Check", bold_label_style), Paragraph(analysis['necessity_check'], body_style)],
        [Paragraph("Fraud Pattern Detection", bold_label_style), Paragraph(analysis['historical_warnings'], body_style)]
    ]
    
    audit_table = Table(audit_data, colWidths=[160, 360])
    audit_table.setStyle(TableStyle([
        ('BOX', (0,0), (-1,-1), 0.5, colors.HexColor('#cbd5e1')),
        ('INNERGRID', (0,0), (-1,-1), 0.5, colors.HexColor('#e2e8f0')),
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('BOTTOMPADDING', (0,0), (-1,-1), 8),
        ('TOPPADDING', (0,0), (-1,-1), 8),
        ('LEFTPADDING', (0,0), (-1,-1), 8),
    ]))
    story.append(audit_table)
    story.append(Spacer(1, 15))
    
    # 4. Detected Problems / Issues
    story.append(Paragraph("Anomalies and Flags Detected", h2_style))
    issues_list = json.loads(analysis['issues_found']) if analysis['issues_found'] else []
    for issue in issues_list:
        story.append(Paragraph(f"• <font color='red'><b>{issue}</b></font>", body_style))
        story.append(Spacer(1, 3))
        
    story.append(Spacer(1, 10))
    
    # 5. AI Explanation
    story.append(Paragraph("AI Auditor Summary Explanation", h2_style))
    story.append(Paragraph(analysis['ai_reason'], body_style))
    story.append(Spacer(1, 20))
    
    # Footer Notice
    story.append(Paragraph("<i>Disclaimer: This report was compiled by the MediClaim Generative AI Platform and is intended for licensed Claim Investigators and Insurance Officers. Final approval actions remain subject to corporate healthcare guidelines.</i>", ParagraphStyle(name='FooterNote', parent=body_style, fontSize=8, leading=10, textColor=colors.HexColor('#94a3b8'))))
    
    doc.build(story)

# Database startup hook
with app.app_context():
    init_db()

if __name__ == '__main__':
    app.run(debug=True)
