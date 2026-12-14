from flask import Flask, render_template, request, redirect, url_for, flash, Response
from werkzeug.utils import secure_filename
import sqlite3, os, csv, io
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
DB = BASE / 'civicpulse.db'
UPLOAD_DIR = BASE / 'static' / 'uploads'
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp'}
app = Flask(__name__)
app.secret_key = os.environ.get('CIVICPULSE_SECRET', 'change-this-before-deployment')
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024

CATEGORIES = {
    'Road damage': ['pothole', 'road', 'crack', 'street damage', 'broken road'],
    'Waste & sanitation': ['garbage', 'waste', 'dump', 'trash', 'overflowing bin', 'litter', 'dirty', 'unclean', 'rubbish'],
    'Water leakage': ['water', 'leak', 'pipe', 'burst'],
    'Streetlight': ['streetlight', 'street light', 'lamp', 'dark road', 'light not working'],
    'Drainage': ['drain', 'sewage', 'blocked', 'flood', 'stagnant']
}

def classify(text):
    value = text.lower()
    scores = {cat: sum(1 for word in words if word in value) for cat, words in CATEGORIES.items()}
    best = max(scores, key=scores.get)
    if scores[best] == 0:
        return 'Other', 0.45
    total = sum(scores.values())
    return best, round(min(0.98, 0.60 + 0.12 * scores[best] + 0.04 * scores[best] / max(total, 1)), 2)

def priority(category, description):
    value = description.lower()
    score = 25
    if category in ('Water leakage', 'Drainage'): score += 20
    if category == 'Road damage': score += 15
    if category == 'Waste & sanitation': score += 10
    if any(w in value for w in ['accident', 'danger', 'school', 'hospital', 'flood', 'injury', 'urgent', 'overflowing']): score += 30
    if any(w in value for w in ['large', 'major', 'many', 'severe', 'blocked', 'spreading']): score += 15
    return min(score, 100)

def is_dirty(category, text):
    value = text.lower()
    return category == 'Waste & sanitation' or any(w in value for w in ['dirty', 'unclean', 'garbage', 'litter', 'rubbish', 'overflowing bin', 'waste pile'])

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.execute('''CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, description TEXT NOT NULL,
            area TEXT NOT NULL, category TEXT NOT NULL, confidence REAL NOT NULL,
            priority INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'Received',
            created_at TEXT NOT NULL, latitude REAL, longitude REAL, landmark TEXT,
            image TEXT, reporter TEXT, dirty_flag INTEGER NOT NULL DEFAULT 0
        )''')
        existing = {r['name'] for r in con.execute('PRAGMA table_info(reports)').fetchall()}
        migrations = {
            'latitude': 'REAL', 'longitude': 'REAL', 'landmark': 'TEXT', 'image': 'TEXT',
            'reporter': 'TEXT', 'dirty_flag': 'INTEGER NOT NULL DEFAULT 0'
        }
        for name, kind in migrations.items():
            if name not in existing:
                con.execute(f'ALTER TABLE reports ADD COLUMN {name} {kind}')
        if con.execute('SELECT COUNT(*) FROM reports').fetchone()[0] == 0:
            samples = [
                ('Deep pothole near school', 'Large pothole on the main road near the government school; vehicles are swerving and it may cause an accident.', 'Jayanagar 4th Block', 'Road damage', .92, 70, 'In progress', 12.9250, 77.5838, 'Near government school', None, 'Demo citizen', 0),
                ('Garbage overflowing at bus stop', 'Garbage bins are overflowing near the bus stop and waste is spread across the footpath. Unclean public area.', 'BTM Layout', 'Waste & sanitation', .88, 70, 'Received', 12.9166, 77.6101, 'Near bus stop', None, 'Demo citizen', 1),
                ('Water pipe leakage', 'Continuous water leakage from a broken pipe near the public park.', 'Rajajinagar', 'Water leakage', .91, 45, 'Resolved', 13.0108, 77.5550, 'Public park entrance', None, 'Demo citizen', 0),
                ('Streetlight not working', 'The street light is not working on a dark road.', 'Malleshwaram', 'Streetlight', .86, 25, 'Received', 13.0031, 77.5643, '6th Cross', None, 'Demo citizen', 0),
                ('Illegal waste dumping', 'A large waste pile and plastic litter are creating a dirty spot beside the community park.', 'Koramangala', 'Waste & sanitation', .90, 65, 'In progress', 12.9352, 77.6245, 'Community park side gate', None, 'Demo citizen', 1)
            ]
            con.executemany('''INSERT INTO reports(title,description,area,category,confidence,priority,status,created_at,latitude,longitude,landmark,image,reporter,dirty_flag)
                VALUES(?,?,?,?,?,?,?, ?,?,?,?,?,?,?)''', [(*r[:7], datetime.now().strftime('%Y-%m-%d %H:%M'), *r[7:]) for r in samples])

def report_filters():
    q = request.args.get('q', '').strip()
    category = request.args.get('category', '').strip()
    status = request.args.get('status', '').strip()
    dirty = request.args.get('dirty', '').strip()
    sql, args = 'SELECT * FROM reports WHERE 1=1', []
    if q:
        sql += ' AND (title LIKE ? OR description LIKE ? OR area LIKE ? OR landmark LIKE ?)'
        args += [f'%{q}%'] * 4
    if category:
        sql += ' AND category=?'; args.append(category)
    if status:
        sql += ' AND status=?'; args.append(status)
    if dirty == 'yes': sql += ' AND dirty_flag=1'
    sql += ' ORDER BY priority DESC, id DESC'
    return sql, args

@app.route('/')
def index():
    sql, args = report_filters()
    with db() as con:
        reports = con.execute(sql, args).fetchall()
        stats = {
            'total': con.execute('SELECT COUNT(*) FROM reports').fetchone()[0],
            'open': con.execute("SELECT COUNT(*) FROM reports WHERE status!='Resolved'").fetchone()[0],
            'resolved': con.execute("SELECT COUNT(*) FROM reports WHERE status='Resolved'").fetchone()[0],
            'high': con.execute('SELECT COUNT(*) FROM reports WHERE priority>=65').fetchone()[0],
            'dirty': con.execute('SELECT COUNT(*) FROM reports WHERE dirty_flag=1').fetchone()[0],
            'areas': con.execute('SELECT COUNT(DISTINCT area) FROM reports').fetchone()[0]
        }
        categories = [r['category'] for r in con.execute('SELECT DISTINCT category FROM reports ORDER BY category')]
        category_counts = [dict(r) for r in con.execute('SELECT category,COUNT(*) AS total FROM reports GROUP BY category ORDER BY total DESC')]
    map_reports = [dict(r) for r in reports if r['latitude'] is not None and r['longitude'] is not None]
    return render_template('dashboard.html', reports=reports, stats=stats, categories=categories,
                           category_counts=category_counts, map_reports=map_reports,
                           filters={'q':request.args.get('q',''), 'category':request.args.get('category',''), 'status':request.args.get('status',''), 'dirty':request.args.get('dirty','')})

@app.route('/report', methods=['GET', 'POST'])
def report():
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        description = request.form.get('description', '').strip()
        area = request.form.get('area', '').strip()
        landmark = request.form.get('landmark', '').strip()
        reporter = request.form.get('reporter', '').strip() or 'Anonymous citizen'
        try:
            lat_raw, lon_raw = request.form.get('latitude', '').strip(), request.form.get('longitude', '').strip()
            if bool(lat_raw) != bool(lon_raw): raise ValueError()
            lat = float(lat_raw) if lat_raw else None
            lon = float(lon_raw) if lon_raw else None
            if lat is not None and not (-90 <= lat <= 90 and -180 <= lon <= 180): raise ValueError()
        except (ValueError, TypeError):
            flash('Please capture a valid GPS location or leave the coordinates blank.', 'error')
            return render_template('report.html')
        if not title or len(description) < 10 or not area:
            flash('Enter a title, area and a description of at least 10 characters.', 'error')
            return render_template('report.html')
        image_name = None
        upload = request.files.get('photo')
        if upload and upload.filename:
            ext = upload.filename.rsplit('.', 1)[-1].lower() if '.' in upload.filename else ''
            if ext not in ALLOWED_EXTENSIONS:
                flash('Upload an image in JPG, PNG or WEBP format.', 'error')
                return render_template('report.html')
            image_name = f"{datetime.now().strftime('%Y%m%d%H%M%S%f')}_{secure_filename(upload.filename)}"
            upload.save(UPLOAD_DIR / image_name)
        category, confidence = classify(title + ' ' + description)
        score = priority(category, description)
        dirty = int(is_dirty(category, title + ' ' + description))
        with db() as con:
            cur = con.execute('''INSERT INTO reports(title,description,area,category,confidence,priority,status,created_at,latitude,longitude,landmark,image,reporter,dirty_flag)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)''', (title, description, area, category, confidence, score, 'Received', datetime.now().strftime('%Y-%m-%d %H:%M'), lat, lon, landmark, image_name, reporter, dirty))
            report_id = cur.lastrowid
        return render_template('success.html', report_id=report_id, category=category, score=score, dirty=bool(dirty))
    return render_template('report.html')

@app.route('/update/<int:report_id>', methods=['POST'])
def update(report_id):
    status = request.form.get('status')
    if status not in ('Received', 'In progress', 'Resolved'): status = 'Received'
    with db() as con: con.execute('UPDATE reports SET status=? WHERE id=?', (status, report_id))
    flash(f'Report #{report_id} updated to {status}.', 'success')
    return redirect(url_for('index'))

@app.route('/export.csv')
def export_csv():
    sql, args = report_filters()
    with db() as con: rows = con.execute(sql, args).fetchall()
    output = io.StringIO(); writer = csv.writer(output)
    writer.writerow(['ID','Title','Description','Area','Landmark','Category','Priority','Status','Dirty place','Latitude','Longitude','Created'])
    for r in rows:
        writer.writerow([r['id'],r['title'],r['description'],r['area'],r['landmark'],r['category'],r['priority'],r['status'],'Yes' if r['dirty_flag'] else 'No',r['latitude'],r['longitude'],r['created_at']])
    return Response('\ufeff' + output.getvalue(), mimetype='text/csv', headers={'Content-Disposition':'attachment; filename=civicpulse_reports.csv'})

@app.route('/health')
def health(): return {'status':'ok','app':'CivicPulse AI'}

@app.errorhandler(413)
def too_large(_):
    flash('Image is too large. Maximum upload size is 5 MB.', 'error')
    return redirect(url_for('report'))

if __name__ == '__main__':
    init_db()
    app.run(host='127.0.0.1', port=5000, debug=True)
