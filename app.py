import os, sqlite3
from flask import Flask, render_template, request, redirect, url_for, session, g, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
import pandas as pd

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "bookvault-2026-super-secret-change-me")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "bookvault.db")
CSV_PATH = os.path.join(BASE_DIR, "data", "books.csv")

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(e=None):
    db = g.pop("db", None)
    if db is not None: db.close()

def init_db():
    db = get_db()
    db.execute("""CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
    db.execute("""CREATE TABLE IF NOT EXISTS wishlist (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, book_id INTEGER NOT NULL, UNIQUE(user_id, book_id), FOREIGN KEY(user_id) REFERENCES users(id))""")
    db.commit()

with app.app_context():
    init_db()

def load_books():
    df = pd.read_csv(CSV_PATH)
    df = df.fillna("")
    df["amazon_link"] = df.apply(lambda r: f"https://www.amazon.it/s?k={str(r['Name']).replace(' ','+')}+{str(r['Author']).replace(' ','+')}", axis=1)
    return df

def get_wishlist_ids(user_id):
    if not user_id: return set()
    db = get_db()
    rows = db.execute("SELECT book_id FROM wishlist WHERE user_id=?", (user_id,)).fetchall()
    return {r["book_id"] for r in rows}

@app.route("/")
def index():
    df = load_books()
    search = request.args.get("q","").strip().lower()
    genre = request.args.get("genre","")
    sort = request.args.get("sort","reviews")
    year = request.args.get("year","")
    if search:
        df = df[df["Name"].str.lower().str.contains(search, na=False) | df["Author"].str.lower().str.contains(search, na=False)]
    if genre: df = df[df["Genre"]==genre]
    if year:
        try: df = df[df["Year"]==int(year)]
        except: pass
    if sort=="price_low": df=df.sort_values("Price")
    elif sort=="price_high": df=df.sort_values("Price", ascending=False)
    elif sort=="rating": df=df.sort_values("User Rating", ascending=False)
    elif sort=="year": df=df.sort_values("Year", ascending=False)
    else: df=df.sort_values("Reviews", ascending=False)
    genres = sorted(load_books()["Genre"].unique().tolist())
    years = sorted(load_books()["Year"].unique().tolist(), reverse=True)
    books = df.to_dict(orient="records")
    return render_template("index.html", books=books, genres=genres, years=years, wishlist_ids=get_wishlist_ids(session.get("user_id")), search=search, genre=genre, sort=sort, year=year, total=len(books))

@app.route("/book/<int:book_id>")
def book_detail(book_id):
    df = load_books()
    row = df[df["Id"]==book_id]
    if row.empty: return redirect(url_for("index"))
    book = row.iloc[0].to_dict()
    similar = df[(df["Genre"]==book["Genre"]) & (df["Id"]!=book_id)].sort_values("Reviews", ascending=False).head(4).to_dict(orient="records")
    return render_template("book.html", b=book, similar=similar, in_wishlist=book_id in get_wishlist_ids(session.get("user_id")))

@app.route("/analysis")
def analysis():
    df = load_books()
    return render_template("analysis.html", total=len(df), avg_price=round(df["Price"].mean(),2), avg_rating=round(df["User Rating"].mean(),2), avg_reviews=int(df["Reviews"].mean()), total_reviews=int(df["Reviews"].sum()),
        top_rated=df.sort_values("User Rating", ascending=False).head(10).to_dict(orient="records"),
        most_reviewed=df.sort_values("Reviews", ascending=False).head(10).to_dict(orient="records"),
        cheapest=df.sort_values("Price").head(10).to_dict(orient="records"),
        genre_counts=df["Genre"].value_counts().to_dict(),
        top_authors=df["Author"].value_counts().head(10).to_dict(),
        fiction_avg=round(df[df["Genre"]=="Fiction"]["Price"].mean(),2),
        nonfiction_avg=round(df[df["Genre"]=="Non Fiction"]["Price"].mean(),2))

@app.route("/signup", methods=["GET","POST"])
def signup():
    if request.method=="POST":
        username=request.form.get("username","").strip()
        email=request.form.get("email","").strip().lower()
        password=request.form.get("password","")
        if not username or not email or len(password)<6:
            flash("Compila tutto. Password minimo 6 caratteri.","error"); return redirect(url_for("signup"))
        db=get_db()
        try:
            db.execute("INSERT INTO users (username,email,password) VALUES (?,?,?)",(username,email,generate_password_hash(password))); db.commit()
        except sqlite3.IntegrityError:
            flash("Username o email già usati.","error"); return redirect(url_for("signup"))
        flash("Account creato! Ora fai login.","success"); return redirect(url_for("login"))
    return render_template("signup.html")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method=="POST":
        email=request.form.get("email","").strip().lower()
        password=request.form.get("password","")
        db=get_db()
        user=db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password"], password):
            session["user_id"]=user["id"]; session["username"]=user["username"]; session["email"]=user["email"]
            return redirect(url_for("index"))
        flash("Email o password errati.","error"); return redirect(url_for("login"))
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear(); return redirect(url_for("index"))

@app.route("/profile")
def profile():
    if "user_id" not in session: return redirect(url_for("login"))
    db=get_db()
    count=db.execute("SELECT COUNT(*) as c FROM wishlist WHERE user_id=?", (session["user_id"],)).fetchone()["c"]
    return render_template("profile.html", wishlist_count=count)

@app.route("/wishlist")
def wishlist():
    if "user_id" not in session: return redirect(url_for("login"))
    df=load_books(); ids=get_wishlist_ids(session["user_id"])
    books=[b for b in df.to_dict(orient="records") if b["Id"] in ids]
    total=sum(b["Price"] for b in books)
    return render_template("wishlist.html", books=books, total=round(total,2))

@app.route("/wishlist/toggle/<int:book_id>", methods=["POST"])
def toggle_wishlist(book_id):
    if "user_id" not in session: return redirect(url_for("login"))
    db=get_db()
    exists=db.execute("SELECT id FROM wishlist WHERE user_id=? AND book_id=?", (session["user_id"], book_id)).fetchone()
    if exists: db.execute("DELETE FROM wishlist WHERE user_id=? AND book_id=?", (session["user_id"], book_id))
    else: db.execute("INSERT INTO wishlist (user_id,book_id) VALUES (?,?)", (session["user_id"], book_id))
    db.commit()
    return redirect(request.referrer or url_for("index"))

@app.route("/terms")
def terms(): return render_template("terms.html")
@app.route("/privacy")
def privacy(): return render_template("privacy.html")
@app.route("/cookies")
def cookies(): return render_template("cookies.html")
@app.route("/faq")
def faq(): return render_template("faq.html")
@app.route("/contact")
def contact(): return render_template("contact.html")

if __name__=="__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT",5000)))
