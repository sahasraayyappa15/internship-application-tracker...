"""
Internship Application Programme
--------------------------------
Run with:  streamlit run app.py

Features
- Students: browse internships, apply with resume upload, track status by email
- Admin: add internships, review applications, update status, download CSV
"""

import os
import re
import sqlite3
import uuid
from datetime import date, datetime

import pandas as pd
import streamlit as st

# ----------------------------------------------------------------------------
# Config
# ----------------------------------------------------------------------------
DB_FILE = "internships.db"
UPLOAD_DIR = "resumes"
ADMIN_PASSWORD = "admin123"  # change this before using for real
STATUSES = ["Submitted", "Under Review", "Shortlisted", "Interview Scheduled",
            "Selected", "Rejected"]

os.makedirs(UPLOAD_DIR, exist_ok=True)

st.set_page_config(page_title="Internship Portal", page_icon="🎓", layout="wide")


# ----------------------------------------------------------------------------
# Database helpers
# ----------------------------------------------------------------------------
def get_conn():
    return sqlite3.connect(DB_FILE)


def init_db():
    with get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS internships (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                company TEXT NOT NULL,
                location TEXT,
                duration TEXT,
                stipend TEXT,
                description TEXT,
                deadline TEXT
            )""")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                internship_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                phone TEXT,
                college TEXT,
                degree TEXT,
                year TEXT,
                cgpa REAL,
                skills TEXT,
                cover_letter TEXT,
                resume_path TEXT,
                status TEXT DEFAULT 'Submitted',
                applied_on TEXT,
                FOREIGN KEY (internship_id) REFERENCES internships(id)
            )""")
        # Seed sample data on first run
        count = conn.execute("SELECT COUNT(*) FROM internships").fetchone()[0]
        if count == 0:
            samples = [
                ("Python Developer Intern", "TechNova Solutions", "Hyderabad",
                 "3 months", "₹15,000/month",
                 "Work on backend APIs using Python and Flask. Basic SQL knowledge needed.",
                 "2026-12-31"),
                ("Data Analyst Intern", "DataBridge Analytics", "Remote",
                 "6 months", "₹12,000/month",
                 "Clean datasets, build dashboards and generate insights using Pandas and Power BI.",
                 "2027-01-15"),
                ("UI/UX Design Intern", "PixelCraft Studio", "Bengaluru",
                 "2 months", "₹10,000/month",
                 "Design wireframes and prototypes in Figma for mobile apps.",
                 "2026-12-20"),
            ]
            conn.executemany(
                """INSERT INTO internships
                   (title, company, location, duration, stipend, description, deadline)
                   VALUES (?,?,?,?,?,?,?)""", samples)


def query_df(sql, params=()):
    with get_conn() as conn:
        return pd.read_sql_query(sql, conn, params=params)


def execute(sql, params=()):
    with get_conn() as conn:
        conn.execute(sql, params)


# ----------------------------------------------------------------------------
# Validation helpers
# ----------------------------------------------------------------------------
def valid_email(email: str) -> bool:
    return re.match(r"^[\w\.\-+]+@[\w\-]+\.[\w\.\-]+$", email) is not None


def valid_phone(phone: str) -> bool:
    return re.match(r"^[6-9]\d{9}$", phone) is not None


def is_open(deadline_str: str) -> bool:
    try:
        return datetime.strptime(deadline_str, "%Y-%m-%d").date() >= date.today()
    except (ValueError, TypeError):
        return True


# ----------------------------------------------------------------------------
# Pages
# ----------------------------------------------------------------------------
def page_home():
    st.title("🎓 Internship Application Programme")
    st.write("Find an internship, apply online, and track your application status.")

    internships = query_df("SELECT * FROM internships")
    apps = query_df("SELECT * FROM applications")

    c1, c2, c3 = st.columns(3)
    c1.metric("Internships listed", len(internships))
    c2.metric("Applications received", len(apps))
    c3.metric("Students selected", int((apps["status"] == "Selected").sum()) if len(apps) else 0)

    st.subheader("How it works")
    st.markdown(
        "1. Go to **Browse & Apply** and pick an internship.\n"
        "2. Fill in your details and upload your resume.\n"
        "3. Use **Track Application** with your email to see your status."
    )


def page_browse_apply():
    st.title("📋 Browse & Apply")
    internships = query_df("SELECT * FROM internships ORDER BY id DESC")

    if internships.empty:
        st.info("No internships available right now.")
        return

    # Search / filter
    col1, col2 = st.columns([2, 1])
    search = col1.text_input("Search by title or company")
    locations = ["All"] + sorted(internships["location"].dropna().unique().tolist())
    loc = col2.selectbox("Location", locations)

    filtered = internships
    if search:
        mask = (filtered["title"].str.contains(search, case=False, na=False) |
                filtered["company"].str.contains(search, case=False, na=False))
        filtered = filtered[mask]
    if loc != "All":
        filtered = filtered[filtered["location"] == loc]

    if filtered.empty:
        st.warning("No internships match your search.")
        return

    for _, row in filtered.iterrows():
        open_now = is_open(row["deadline"])
        badge = "🟢 Open" if open_now else "🔴 Closed"
        with st.expander(f"{row['title']} — {row['company']}   |   {badge}"):
            st.write(row["description"])
            st.caption(f"📍 {row['location']}   •   ⏱ {row['duration']}   •   "
                       f"💰 {row['stipend']}   •   📅 Apply by {row['deadline']}")

    st.divider()
    st.subheader("Apply now")

    open_internships = filtered[filtered["deadline"].apply(is_open)]
    if open_internships.empty:
        st.warning("All matching internships are closed.")
        return

    options = {f"{r['title']} — {r['company']} (ID {r['id']})": int(r["id"])
               for _, r in open_internships.iterrows()}

    with st.form("apply_form", clear_on_submit=True):
        chosen = st.selectbox("Select internship", list(options.keys()))

        c1, c2 = st.columns(2)
        name = c1.text_input("Full name *")
        email = c2.text_input("Email *")
        phone = c1.text_input("Phone (10 digits) *")
        college = c2.text_input("College / University *")
        degree = c1.text_input("Degree / Branch *", placeholder="B.Tech CSE")
        year = c2.selectbox("Year of study", ["1st", "2nd", "3rd", "4th", "Graduated"])
        cgpa = c1.number_input("CGPA", min_value=0.0, max_value=10.0, step=0.1, value=7.0)
        skills = c2.text_input("Skills (comma separated)", placeholder="Python, SQL, Excel")
        cover = st.text_area("Why do you want this internship?", height=120)
        resume = st.file_uploader("Upload resume (PDF/DOCX) *", type=["pdf", "docx"])

        submitted = st.form_submit_button("Submit application")

    if submitted:
        errors = []
        if not name.strip():
            errors.append("Name is required.")
        if not valid_email(email.strip()):
            errors.append("Enter a valid email.")
        if not valid_phone(phone.strip()):
            errors.append("Enter a valid 10-digit Indian mobile number.")
        if not college.strip() or not degree.strip():
            errors.append("College and degree are required.")
        if resume is None:
            errors.append("Please upload your resume.")

        internship_id = options[chosen]
        if not errors:
            dup = query_df(
                "SELECT id FROM applications WHERE LOWER(email)=? AND internship_id=?",
                (email.strip().lower(), internship_id))
            if not dup.empty:
                errors.append("You have already applied for this internship with this email.")

        if errors:
            for e in errors:
                st.error(e)
            return

        ext = os.path.splitext(resume.name)[1]
        saved_name = f"{uuid.uuid4().hex}{ext}"
        path = os.path.join(UPLOAD_DIR, saved_name)
        with open(path, "wb") as f:
            f.write(resume.getbuffer())

        execute("""INSERT INTO applications
                   (internship_id, name, email, phone, college, degree, year, cgpa,
                    skills, cover_letter, resume_path, status, applied_on)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (internship_id, name.strip(), email.strip().lower(), phone.strip(),
                 college.strip(), degree.strip(), year, cgpa, skills.strip(),
                 cover.strip(), path, "Submitted",
                 datetime.now().strftime("%Y-%m-%d %H:%M")))
        st.success("✅ Application submitted! Use 'Track Application' to check your status.")
        st.balloons()


def page_track():
    st.title("🔍 Track Application")
    email = st.text_input("Enter the email you applied with").strip().lower()
    if st.button("Check status"):
        if not valid_email(email):
            st.error("Enter a valid email.")
            return
        df = query_df("""
            SELECT a.id AS 'App ID', i.title AS Internship, i.company AS Company,
                   a.status AS Status, a.applied_on AS 'Applied On'
            FROM applications a JOIN internships i ON a.internship_id = i.id
            WHERE LOWER(a.email) = ?
            ORDER BY a.id DESC""", (email,))
        if df.empty:
            st.warning("No applications found for this email.")
        else:
            st.dataframe(df, use_container_width=True, hide_index=True)


def page_admin():
    st.title("🛠 Admin Panel")

    if not st.session_state.get("is_admin"):
        pwd = st.text_input("Admin password", type="password")
        if st.button("Login"):
            if pwd == ADMIN_PASSWORD:
                st.session_state["is_admin"] = True
                st.rerun()
            else:
                st.error("Incorrect password.")
        return

    if st.sidebar.button("Logout"):
        st.session_state["is_admin"] = False
        st.rerun()

    tab1, tab2, tab3 = st.tabs(["📥 Applications", "➕ Add Internship", "📊 Manage Listings"])

    # ---- Applications ----
    with tab1:
        apps = query_df("""
            SELECT a.*, i.title AS internship_title, i.company
            FROM applications a JOIN internships i ON a.internship_id = i.id
            ORDER BY a.id DESC""")
        if apps.empty:
            st.info("No applications yet.")
        else:
            f1, f2 = st.columns(2)
            status_filter = f1.selectbox("Filter by status", ["All"] + STATUSES)
            title_filter = f2.selectbox("Filter by internship",
                                        ["All"] + sorted(apps["internship_title"].unique().tolist()))
            view = apps
            if status_filter != "All":
                view = view[view["status"] == status_filter]
            if title_filter != "All":
                view = view[view["internship_title"] == title_filter]

            show_cols = ["id", "name", "email", "phone", "college", "degree", "year",
                         "cgpa", "skills", "internship_title", "company", "status", "applied_on"]
            st.dataframe(view[show_cols], use_container_width=True, hide_index=True)

            st.download_button("⬇ Download CSV", view[show_cols].to_csv(index=False),
                               file_name="applications.csv", mime="text/csv")

            st.subheader("Review an application")
            if not view.empty:
                app_id = st.selectbox("Application ID", view["id"].tolist())
                rec = apps[apps["id"] == app_id].iloc[0]
                st.markdown(f"**{rec['name']}** — {rec['internship_title']} at {rec['company']}")
                st.write(f"**Cover letter:** {rec['cover_letter'] or '—'}")

                if rec["resume_path"] and os.path.exists(rec["resume_path"]):
                    with open(rec["resume_path"], "rb") as f:
                        st.download_button("📄 Download resume", f.read(),
                                           file_name=os.path.basename(rec["resume_path"]))

                new_status = st.selectbox("Update status", STATUSES,
                                          index=STATUSES.index(rec["status"]))
                if st.button("Save status"):
                    execute("UPDATE applications SET status=? WHERE id=?", (new_status, int(app_id)))
                    st.success("Status updated.")
                    st.rerun()

    # ---- Add internship ----
    with tab2:
        with st.form("add_internship", clear_on_submit=True):
            title = st.text_input("Title *")
            company = st.text_input("Company *")
            c1, c2, c3 = st.columns(3)
            location = c1.text_input("Location")
            duration = c2.text_input("Duration", placeholder="3 months")
            stipend = c3.text_input("Stipend", placeholder="₹10,000/month")
            deadline = st.date_input("Application deadline", min_value=date.today())
            desc = st.text_area("Description")
            if st.form_submit_button("Add internship"):
                if not title.strip() or not company.strip():
                    st.error("Title and company are required.")
                else:
                    execute("""INSERT INTO internships
                               (title, company, location, duration, stipend, description, deadline)
                               VALUES (?,?,?,?,?,?,?)""",
                            (title.strip(), company.strip(), location, duration, stipend,
                             desc, deadline.strftime("%Y-%m-%d")))
                    st.success("Internship added.")

    # ---- Manage listings ----
    with tab3:
        internships = query_df("""
            SELECT i.id, i.title, i.company, i.deadline,
                   COUNT(a.id) AS applications
            FROM internships i LEFT JOIN applications a ON a.internship_id = i.id
            GROUP BY i.id ORDER BY i.id DESC""")
        st.dataframe(internships, use_container_width=True, hide_index=True)

        if not internships.empty:
            del_id = st.selectbox("Delete internship (and its applications)",
                                  internships["id"].tolist())
            if st.button("🗑 Delete", type="primary"):
                execute("DELETE FROM applications WHERE internship_id=?", (int(del_id),))
                execute("DELETE FROM internships WHERE id=?", (int(del_id),))
                st.success("Deleted.")
                st.rerun()

        st.subheader("Applications per internship")
        if not internships.empty:
            st.bar_chart(internships.set_index("title")["applications"])


# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------
def main():
    init_db()
    st.sidebar.title("🎓 Internship Portal")
    page = st.sidebar.radio("Navigate",
                            ["Home", "Browse & Apply", "Track Application", "Admin"])
    if page == "Home":
        page_home()
    elif page == "Browse & Apply":
        page_browse_apply()
    elif page == "Track Application":
        page_track()
    else:
        page_admin()


if __name__ == "__main__":
    main()
