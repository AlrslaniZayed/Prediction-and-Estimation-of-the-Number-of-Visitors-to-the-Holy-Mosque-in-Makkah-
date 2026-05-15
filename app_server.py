from flask import Flask, Response, render_template_string, render_template, session, url_for, request, jsonify, redirect
import cv2
from ultralytics import YOLO
import requests
import urllib.request
import json
import os, time

from threading import Lock
from datetime import datetime    

from hijri_converter import Hijri
from hijri_converter import Gregorian
from datetime import datetime, timezone


people_count = 0
max_people_count = 0  # <- new
count_lock = Lock()

# -----------------------------
# CONFIG Uploaded video
# -----------------------------
UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'mp4', 'avi'}
stop_detection = False  # global flag to control detection

# -----------------------------
# CONFIG model
# -----------------------------
MODEL_PATH = "best_o.pt"
model = YOLO(MODEL_PATH)

# -----------------------------
# Server IP
# -----------------------------
Server = "192.168.8.142"
port = 5000

# -----------------------------
# import database class
# -----------------------------
from dbase import db

# -----------------------------
# FLASK APP
# -----------------------------
app = Flask(__name__, template_folder='./templates')
app.secret_key = '1a2c3c4d5x'
app.config['SESSION_TYPE'] = 'filesystem'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


# Custom Jinja filter to format Unix timestamp
@app.template_filter('datetimeformat')
def datetimeformat(value, format="%Y-%m-%d %H:%M:%S"):
    try:
        # If value is an integer timestamp
        if isinstance(value, int):
            return datetime.fromtimestamp(value).strftime(format)
        # If value is already a datetime object
        elif isinstance(value, datetime):
            return value.strftime(format)
        else:
            return str(value)
    except Exception:
        return str(value)

@app.route("/api_hijri/<int:ts>")
def api_hijri(ts):
    dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    h = Gregorian(dt.year, dt.month, dt.day).to_hijri()
    return {
        "hijri": f"{h.year}-{h.month:02d}-{h.day:02d}"
    }

def api_hijri_month(ts): # timestape 
    dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    h = Gregorian(dt.year, dt.month, dt.day).to_hijri()
    return [h.month , h.day]

def api_hijri_year(ts):
    dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    h = Gregorian(dt.year, dt.month, dt.day).to_hijri()
    return [h.year , h.day]

# -----------------------------
# Video source
# -----------------------------
#cap = cv2.VideoCapture("test.mp4")  # or 0 for webcam

# -----------------------------
# DETECTION
# -----------------------------
def generate_frames(video_path):
    global people_count, max_people_count, stop_detection, cap  
    cap = cv2.VideoCapture(video_path)  # detect from uploaded video
    while True:
        if stop_detection:  # stop if flag is True
            break

        success, frame = cap.read()
        if not success:
            break

        results = model(frame, conf=0.3, iou=0.5)
        count = 0

        for r in results:
            if r.boxes is None:
                continue

            for box in r.boxes:
                if int(box.cls[0]) == 0:
                    count += 1
                    x1, y1, x2, y2 = map(int, box.xyxy[0])
                    conf = float(box.conf[0])
                    cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                    cv2.putText(frame, f"Person {conf:.2f}", (x1, y1 - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)

        with count_lock:
            people_count = count
            if people_count > max_people_count:
                max_people_count = people_count  # update max

        cv2.putText(frame, f"People Count: {people_count}", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 255), 3)
        cv2.putText(frame, f"Max Count: {max_people_count}", (20, 80), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 0, 0), 3)

        _, buffer = cv2.imencode('.jpg', frame)
        frame_bytes = buffer.tobytes()
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')

    cap.release()
    cv2.destroyAllWindows()

@app.route("/loadvideo/<string:video_path>")
def loadvideo(video_path):
    return render_template("loadvideo.html", video_path=video_path)  # simple HTML with "Start tDCS" button
#-----------------------------------
# Count functions: current count and max count
#-----------------------------------
@app.route("/people_count")
def get_people_count():
    global people_count
    with count_lock:
        count = people_count
    return jsonify({"count": count})

@app.route("/max_people_count")
def get_max_people_count():
    global max_people_count
    with count_lock:
        max_count = max_people_count
    return jsonify({"max_count": max_count})

#-----------------------------------
# Web functions
#-----------------------------------
@app.route("/")
def index():
    return render_template("index.html", title="Crowd System")  # simple HTML with "Start tDCS" button


@app.route("/register", methods=["POST", "GET"])
def register():
    if request.method == "POST":
        fullname = request.form["fullname"]
        mobile = request.form["mobile"]
        email = request.form["email"]
        username = request.form["username"]
        password = request.form["password"]
        roleid = request.form["roleid"]
        # add to database
        con = db.connect()
        sql = "INSERT INTO users (roleid, fullname, mobile, email, username, password) "
        sql += " VALUES ('" + roleid + "', '" + fullname + "', '" + mobile + "', '" + email + "', '" + username + "', '" + password + "')"
        db.crudQry(con, sql)
        return redirect(url_for("login"))
    return render_template("register.html", title="Crowd System::Registration")  


@app.route("/login", methods=["POST", "GET"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        # check database
        con = db.connect()
        sql = "SELECT * FROM users WHERE username = '" + username + "' AND password = '" + password + "'"
        rows = db.selectQry(con, sql)
        if len(rows) == 1:
            session["logged"] = True
            session["userid"] = rows[0]["userid"]
            session["username"] = username
            session["roleid"] = rows[0]["roleid"]
            return redirect(url_for("dashboard"))
        else:
            return render_template("login.html", title="Crowd System::Login", msg = "اسم مستخدم/كلمة مرور خاطئة")  
    return render_template("login.html", title="Crowd System::Login", msg = "")  

@app.route("/guest", methods=["POST", "GET"])
def guest():
    session["logged"] = True
    session["userid"] = 0
    session["username"] = "Guest"
    session["roleid"] = 2
    return redirect(url_for("dashboard"))

@app.route('/logout')
def logout():
    session["id"] = ""
    session["logged"] = False
    session["roleid"] = ""
    session["username"] = ""
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
def dashboard():
    if "logged" in session:
        userid = session["userid"]
        con = db.connect()

        if str(userid) == "0":  # Guest user
            user = {'userid': 0, 'roleid': 3, 'username': 'Guest', 'password': '', 'fullname': 'Guest', 'email': '', 'mobile': '000'}
        else:
            # Get user info
            qry_user = f"SELECT * FROM users WHERE userid = '{userid}'"
            print(qry_user)
            user = db.selectQry(con, qry_user)[0]

        # Get all results for this user
        qry_results = f"""
        SELECT r.*, u.roleid 
        FROM results r 
        JOIN users u ON r.userid = u.userid 
        WHERE r.userid = '{userid}'
        """
        results = db.selectQry(con, qry_results)

        # Months (Hijri names)
        months_ar = {
            "1":"محرم","2":"صفر","3":"ربيع الأول", "4":"ربيع الآخر",
            "5":"جمادى الأولى", "6":"جمادى الآخرة", "7":"رجب",
            "8":"شعبان", "9":"رمضان", "10":"شوال", "11":"ذو القعدة", "12":"ذو الحجة"
        }


        data = {"1":[], "2":[], "3":[], "4":[], "5":[], "6":[], "7":[], "8":[], "9":[], "10":[], "11":[], "12":[]}
        data = {str(i): {} for i in range(1, 13)}

        for month in range(1, 13):
            data[str(month)]["firsthalf"] = {str(i): 0 for i in range(1, 16)}
            data[str(month)]["secondhalf"] = {str(i): 0 for i in range(16, 32)}

        # Process results
        for row in results:
            month = api_hijri_month(row['createdon'])[0] # get hijri month


            # ✅ Half-month split
            day_of_month = api_hijri_month(row['createdon'])[1]
            #print("day: " + str(day_of_month))
            #print("month: " + str(month))

            value = row['resultcount']
            for mon in range(1,13):
                if str(month) == str(mon):
                    print("Month equals")
                    if day_of_month <= 15:
                        print("-----")
                        print(data[str(month)]["firsthalf"][str(day_of_month)])
                        data[str(month)]["firsthalf"][str(day_of_month)] += value
                    else:
                        data[str(month)]["secondhalf"][str(day_of_month)] += value

        return render_template(
            "dashboard.html",
            title="Crowd System::Dashboard",
            user=user,
            data=data,
            months=months_ar
        )

    return redirect(url_for("login"))


@app.route("/sitedata")
def sitedata():
    if "logged" in session:
        userid = session["userid"]
        con = db.connect()

        if str(userid) == "0":  # Guest user
            user = {'userid': 0, 'roleid': 3, 'username': 'Guest', 'password': '', 'fullname': 'Guest', 'email': '', 'mobile': '000'}
        else:
            # Get user info
            qry_user = f"SELECT * FROM users WHERE userid = '{userid}'"
            print(qry_user)
            user = db.selectQry(con, qry_user)[0]

        # Get all results for this user
        qry_results = f"""
        SELECT r.*, u.roleid 
        FROM results r 
        JOIN users u ON r.userid = u.userid 
        WHERE r.userid = '{userid}'
        """
        results = db.selectQry(con, qry_results)

        # Months (Hijri names)
        months_ar = {
            "1":"محرم","2":"صفر","3":"ربيع الأول", "4":"ربيع الآخر",
            "5":"جمادى الأولى", "6":"جمادى الآخرة", "7":"رجب",
            "8":"شعبان", "9":"رمضان", "10":"شوال", "11":"ذو القعدة", "12":"ذو الحجة"
        }


        data = {"1":[], "2":[], "3":[], "4":[], "5":[], "6":[], "7":[], "8":[], "9":[], "10":[], "11":[], "12":[]}
        data = {str(i): {} for i in range(1, 13)}

        for month in range(1, 13):
            data[str(month)]["firsthalf"] = {str(i): 0 for i in range(1, 16)}
            data[str(month)]["secondhalf"] = {str(i): 0 for i in range(16, 32)}

        # Process results
        for row in results:
            month = api_hijri_month(row['createdon'])[0] # get hijri month


            # ✅ Half-month split
            day_of_month = api_hijri_month(row['createdon'])[1]
            #print("day: " + str(day_of_month))
            #print("month: " + str(month))

            value = row['resultcount']
            for mon in range(1,13):
                if str(month) == str(mon):
                    print("Month equals")
                    if day_of_month <= 15:
                        print("-----")
                        print(data[str(month)]["firsthalf"][str(day_of_month)])
                        data[str(month)]["firsthalf"][str(day_of_month)] += value
                    else:
                        data[str(month)]["secondhalf"][str(day_of_month)] += value

        return render_template(
            "sitedata.html",
            title="Crowd System::Dashboard",
            user=user,
            data=data,
            months=months_ar
        )

    return redirect(url_for("login"))

# -----------------------------
# get user Video
# -----------------------------
@app.route("/getVideos")
def getVideos():
    if "logged" in session:
        userid = session["userid"]
        qry = "SELECT * FROM videos WHERE userid = '" + str(userid) + "'"
        con = db.connect()
        videos = db.selectQry(con, qry)

        qry = "SELECT videoid, MAX(resultcount) AS resultcount FROM results WHERE userid = '" + str(userid) + "' GROUP BY userid, videoid"
        con = db.connect()
        counts = db.selectQry(con, qry)

        # Convert counts list to a dict for easy lookup in template
        count_dict = {c["videoid"]: c["resultcount"] for c in counts}

        return render_template("videos.html", title="Crowd System::Videos", videos = videos, counts = count_dict)
    return redirect(url_for("login"))

# -----------------------------
# Upload Video
# -----------------------------
@app.route("/upload", methods=["POST"])
def upload_file():
    if "logged" in session:
        file = request.files['file']

        if file and allowed_file(file.filename):
            ext = os.path.splitext(file.filename)[1]
            timestamp = str(int(time.time()))
            new_filename = timestamp + ext
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], new_filename)
            file.save(filepath)

            # Get date from form or use today if empty
            date_str = request.form.get("createdon")
            print(date_str)
            if date_str:
                ds = date_str.split("-")

                # Example Hijri date
                h = Hijri(int(ds[0]), int(ds[1]), int(ds[2]))  # year-month-day
                print(h)

                # Convert hijri to Gregorian
                g = h.to_gregorian()

                # Convert to datetime
                dt = datetime(g.year, g.month, g.day, tzinfo=timezone.utc)

                # Convert to Unix timestamp
                createdon = int(dt.timestamp())

            else:
                createdon = datetime.now().strftime("%d/%m/%Y")
            

            qry = f"INSERT INTO videos (userid, filename, createdon) VALUES ('{session['userid']}', '{new_filename}', '{createdon}')"
            con = db.connect()
            db.crudQry(con, qry)

            return redirect(url_for("getVideos"))
        return jsonify({"error": "Invalid file"})
    return redirect(url_for("login"))


@app.route("/detection/<string:videoid>/<string:video_name>", methods=["POST", "GET"])
def detection(videoid, video_name):
    global stop_detection
    if "logged" in session:
        con = db.connect()
        qry = f"SELECT * FROM videos WHERE videoid = '{videoid}'"
        videodata = db.selectQry(con, qry)

        # Reset counts each time the page is loaded
        global people_count, max_people_count
        with count_lock:
            people_count = 0
            max_people_count = 0

        stop_detection = False
        
        return render_template("detect.html", title="Crowd System::Detection", video_name = video_name, videoid = videoid, videodata=videodata)
    return redirect(url_for("login"))

# -----------------------------
# Video feed route
# -----------------------------
@app.route('/video_feed')
def video_feed():
    video_name = request.args.get('video')
    if not video_name:
        return "No video selected", 400

    path = os.path.join(app.config['UPLOAD_FOLDER'], video_name)
    if not os.path.exists(path):
        return "Video not found", 404

    return Response(generate_frames(path),
                    mimetype='multipart/x-mixed-replace; boundary=frame')


# -----------------------------
# Video feed route
# -----------------------------
@app.route('/saveData', methods=["POST"])
def saveData():
    global stop_detection
    if "logged" in session:
        counts = request.form.get("counts") # from the form
        createdon = request.form.get("createdon") # from the form
        con = db.connect()
        sql = "INSERT INTO results (userid, videoid, resultcount, createdon) VALUES ('" + str(session["userid"]) + "', '" + request.form.get("videoid") + "', '" + counts + "', '" + str(createdon) + "')"
        db.crudQry(con, sql)
        
        stop_detection = True  # stop detection after saving
        
        return "Data saved to database successfully!"
    return redirect(url_for("login"))



# -----------------------------
# Prediction function with optional date
# -----------------------------
def predict(selecteddate):
    """
    Train Random Forest on monthly people counts
    """
    import pandas as pd
    import numpy as np
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.model_selection import train_test_split
    from sklearn.metrics import mean_squared_error

    # -------------------------
    # Connect using db class
    # -------------------------
    con = db.connect()
    sql = "SELECT createdon as Date, resultcount as People_Count FROM results"
    rows = db.selectQry(con, sql)

    if not rows:
        return json.dumps({"error": "No data in people_count table"})

    # Convert to DataFrame
    df = pd.DataFrame(rows)
    df['Date'] = pd.to_datetime(df['Date'], unit='s')
    df.sort_values('Date', inplace=True)

    # -------------------------
    # Feature engineering
    # -------------------------
    df['month'] = df['Date'].dt.month
    df['year'] = df['Date'].dt.year
    df['month_sin'] = np.sin(2 * np.pi * df['month']/12)
    df['month_cos'] = np.cos(2 * np.pi * df['month']/12)
    df['time_index'] = range(len(df))

    X = df[['year', 'month', 'month_sin', 'month_cos', 'time_index']]
    y = df['People_Count']

    # -------------------------
    # Train-test split
    # -------------------------
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, shuffle=False)

    # -------------------------
    # Train Random Forest
    # -------------------------
    model = RandomForestRegressor(n_estimators=200, random_state=42)
    model.fit(X_train, y_train)

    # -------------------------
    # Predict
    # -------------------------
    if selecteddate:  # Predict for a specific date
        dt = datetime.fromtimestamp(int(selecteddate))
        month = dt.month
        year = dt.year
        month_sin = np.sin(2 * np.pi * month / 12)
        month_cos = np.cos(2 * np.pi * month / 12)
        time_index = len(df)  # continue trend

        X_pred = pd.DataFrame([{
            'year': year,
            'month': month,
            'month_sin': month_sin,
            'month_cos': month_cos,
            'time_index': time_index
        }])
        predicted_count = model.predict(X_pred)[0]

        result_json = {
            'Date': dt.strftime("%Y-%m-%d"),
            'Predicted_People_Count': float(predicted_count)
        }
    else:  # Predict next year
        next_year = df['year'].max() + 1
        future_dates = pd.date_range(start=f'{next_year}-01-01', end=f'{next_year}-12-01', freq='MS')
        future_df = pd.DataFrame({'Date': future_dates})
        future_df['month'] = future_df['Date'].dt.month
        future_df['year'] = future_df['Date'].dt.year
        future_df['month_sin'] = np.sin(2 * np.pi * future_df['month']/12)
        future_df['month_cos'] = np.cos(2 * np.pi * future_df['month']/12)
        future_df['time_index'] = range(len(df), len(df)+len(future_df))

        future_X = future_df[['year', 'month', 'month_sin', 'month_cos', 'time_index']]
        future_df['Predicted_People_Count'] = model.predict(future_X)

        #result_json = future_df[['Date', 'Predicted_People_Count']].to_dict(orient='records')
        result_json = {"Date": dt.date().strftime("%Y-%m-%d"), "Predicted_People_Count": float(predicted_count)}
    return json.dumps(result_json)

# -----------------------------
# Prediction Page
# -----------------------------
@app.route("/predict_page")
def predict_page():
    if "logged" in session:
        return render_template("predict.html")
    return redirect(url_for("login"))

# -----------------------------
# RUN Prediction
# -----------------------------
@app.route("/getpredict", methods=["POST"])
def getpredict():
    month = request.form.get("month")
    yearday = api_hijri_year(time.time())   # this day and year in hijri from current day
    hj = Hijri(int(yearday[0]), int(month), int(yearday[1])) # convert to hijri
    

    # Convert hijri to Gregorian
    gor = hj.to_gregorian()

    # Convert to datetime
    dt = datetime(gor.year, gor.month, gor.day, tzinfo=timezone.utc)

    date_param = int(dt.timestamp())

    try:
        result_json = predict(date_param)
        print(result_json)
        return Response(result_json, mimetype='application/json')
    except Exception as e:
        return jsonify({"error": str(e)})

    
# -----------------------------
# RUN APP
# -----------------------------
if __name__ == "__main__":
    try:
        app.run(debug=True, host=Server, port=port)
    finally:
        running = False
