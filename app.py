from flask import Flask, render_template, request, jsonify, redirect, session
from config import Config

# database
from database.db import db
from database.models import User, HealthRecord

# AI modules
from ai.chat_engine import process_chat, user_memory
from ai.report_analyzer import extract_values
from ai.medical_logic import analyze_report
from ai.nutrition import generate_diet
from ai.human_response import generate_human_response
from ai.sentiment import detect_stress
from ai.prediction import predict_disease

app = Flask(__name__)
app.config.from_object(Config)

db.init_app(app)

# ---------- CREATE DB ----------
with app.app_context():
    db.create_all()

# ---------- LOGIN PAGE ----------
@app.route('/')
def login():
    return render_template('login.html')

# ---------- LOGIN FUNCTION ----------
@app.route('/login', methods=['POST'])
def login_user():
    username = request.form['username']
    password = request.form['password']

    user = User.query.filter_by(username=username, password=password).first()

    if not user:
        user = User(username=username, password=password)
        db.session.add(user)
        db.session.commit()

    session['user_id'] = user.id
    return redirect('/dashboard')

# ---------- DASHBOARD ----------
@app.route('/dashboard')
def dashboard():

    if 'user_id' not in session:
        return redirect('/')

    user = User.query.get(session['user_id'])

    return render_template('index.html', username=user.username)

# ---------- CHAT ----------
@app.route('/chat', methods=['POST'])
def chat():

    data = request.json
    user_id = session.get('user_id')

    # chatbot response
    response = process_chat(user_id, data['message'])

    # stress detection
    stress = detect_stress(data['message'])

    # store stress in memory
    if user_id in user_memory:
        user_memory[user_id]["stress"] = stress

    # convert to UI
    if stress == "High":
        stress_text = "😟 High stress"
    elif stress == "Medium":
        stress_text = "😐 Moderate stress"
    else:
        stress_text = "😊 Low stress"

    return jsonify({
        "response": response,
        "stress": stress_text
    })

# ---------- REPORT UPLOAD ----------
@app.route('/upload-report', methods=['POST'])
def upload():

    user_id = session.get('user_id')

    text = request.form.get("text", "")

    values = extract_values(text)

    memory = user_memory.get(user_id, {})
    symptoms = memory.get("symptoms", [])
    structured = memory.get("structured", {})

    # ML prediction
    ml_disease = None
    if structured:
        ml_disease = predict_disease(structured)

    # report analysis
    conditions, risk = analyze_report(values)

    final_conditions = []

    if ml_disease:
        final_conditions.append(ml_disease)

    final_conditions += conditions

    # diet
    diet = generate_diet(final_conditions, memory.get("stress", "Low"))

    # human response
    response = generate_human_response(
        symptoms,
        final_conditions,
        risk,
        diet,
        disease=ml_disease
    )

    # 🔥 SAVE DATA (VERY IMPORTANT FOR INSIGHTS)
    record = HealthRecord(
        user_id=user_id,
        symptoms=str(symptoms),
        conditions=str(final_conditions),
        risk=risk
    )

    db.session.add(record)
    db.session.commit()

    return jsonify({
        "response": response,
        "diet": diet
    })

# ---------- INSIGHTS ----------
@app.route('/get_insights')
def insights():

    user_id = session.get('user_id')

    records = HealthRecord.query.filter_by(user_id=user_id).all()

    labels = []
    data = []

    for i, r in enumerate(records):
        labels.append(f"Visit {i+1}")

        if r.risk == "High":
            data.append(3)
        elif r.risk == "Medium":
            data.append(2)
        else:
            data.append(1)

    # fallback
    if not labels:
        labels = ["No Data"]
        data = [0]

    return jsonify({
        "labels": labels,
        "data": data
    })

# ---------- RUN ----------
if __name__ == "__main__":
    app.run(debug=True)