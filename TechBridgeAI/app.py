import os
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, redirect, url_for, flash, request, jsonify, session
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv
from groq import Groq

load_dotenv()
app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "change-this-development-secret")
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
    "DATABASE_URL", "mysql+pymysql://root:@127.0.0.1:3306/techbridge_ai"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message_category = "warning"

# -------------------- DATABASE MODELS --------------------
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default="student", nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def is_active(self):
        return True

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    language = db.Column(db.String(80), nullable=False)
    level = db.Column(db.String(40), default="Beginner")
    description = db.Column(db.Text, nullable=False)
    thumbnail = db.Column(db.String(500), default="")
    lessons = db.relationship("Lesson", backref="course", cascade="all, delete-orphan")

class Lesson(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey("course.id"), nullable=False)
    title = db.Column(db.String(150), nullable=False)
    video_url = db.Column(db.String(500), default="")
    content = db.Column(db.Text, default="")
    order_no = db.Column(db.Integer, default=1)

class Enrollment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey("course.id"), nullable=False)
    enrolled_at = db.Column(db.DateTime, default=datetime.utcnow)
    __table_args__ = (db.UniqueConstraint("user_id", "course_id"),)

class LessonProgress(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    lesson_id = db.Column(db.Integer, db.ForeignKey("lesson.id"), nullable=False)
    completed = db.Column(db.Boolean, default=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    __table_args__ = (db.UniqueConstraint("user_id", "lesson_id"),)

class Quiz(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey("course.id"), nullable=True)
    title = db.Column(db.String(150), nullable=False)
    topic = db.Column(db.String(100), default="Programming")
    questions = db.relationship("Question", backref="quiz", cascade="all, delete-orphan")

class Question(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey("quiz.id"), nullable=False)
    question = db.Column(db.Text, nullable=False)
    option_a = db.Column(db.String(300), nullable=False)
    option_b = db.Column(db.String(300), nullable=False)
    option_c = db.Column(db.String(300), nullable=False)
    option_d = db.Column(db.String(300), nullable=False)
    answer = db.Column(db.String(1), nullable=False)
    explanation = db.Column(db.Text, default="")

class QuizResult(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    quiz_id = db.Column(db.Integer, db.ForeignKey("quiz.id"), nullable=False)
    score = db.Column(db.Integer, nullable=False)
    total = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class ChatMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    message = db.Column(db.Text, nullable=False)
    response = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Project(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=False)
    difficulty = db.Column(db.String(40), default="Beginner")

class Submission(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False)
    submission_text = db.Column(db.Text, default="")
    status = db.Column(db.String(30), default="Submitted")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Achievement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    badge_name = db.Column(db.String(100), nullable=False)
    earned_at = db.Column(db.DateTime, default=datetime.utcnow)

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapper(*args, **kwargs):
        if current_user.role != "admin":
            flash("Administrator access is required.", "danger")
            return redirect(url_for("dashboard"))
        return fn(*args, **kwargs)
    return wrapper

def award_badge(user_id, name):
    exists = Achievement.query.filter_by(user_id=user_id, badge_name=name).first()
    if not exists:
        db.session.add(Achievement(user_id=user_id, badge_name=name))
        db.session.commit()

@app.context_processor
def inject_globals():
    return {"site_name": "TechBridge AI"}

# -------------------- PUBLIC / AUTH --------------------
@app.route("/")
def index():
    courses = Course.query.limit(3).all()
    return render_template("index.html", courses=courses)

@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 8:
            flash("Enter your name, a valid email, and a password of at least 8 characters.", "danger")
        elif User.query.filter_by(email=email).first():
            flash("An account with this email already exists.", "warning")
        else:
            user = User(name=name, email=email, role="student")
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            login_user(user)
            flash("Welcome to TechBridge AI!", "success")
            return redirect(url_for("dashboard"))
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(password):
            login_user(user)
            return redirect(url_for("admin" if user.role == "admin" else "dashboard"))
        flash("Incorrect email or password.", "danger")
    return render_template("login.html")

@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))

# -------------------- STUDENT --------------------
@app.route("/dashboard")
@login_required
def dashboard():
    if current_user.role == "admin":
        return redirect(url_for("admin"))
    enrollments = Enrollment.query.filter_by(user_id=current_user.id).all()
    course_ids = [e.course_id for e in enrollments]
    courses = Course.query.filter(Course.id.in_(course_ids)).all() if course_ids else []
    results = QuizResult.query.filter_by(user_id=current_user.id).order_by(QuizResult.created_at.desc()).limit(5).all()
    achievements = Achievement.query.filter_by(user_id=current_user.id).order_by(Achievement.earned_at.desc()).all()
    completed = LessonProgress.query.filter_by(user_id=current_user.id, completed=True).count()
    return render_template("dashboard.html", courses=courses, results=results, achievements=achievements, completed=completed)

@app.route("/courses")
@login_required
def courses():
    return render_template("courses.html", courses=Course.query.order_by(Course.title).all())

@app.route("/course/<int:course_id>")
@login_required
def course_detail(course_id):
    course = Course.query.get_or_404(course_id)
    enrolled = Enrollment.query.filter_by(user_id=current_user.id, course_id=course.id).first()
    progress_ids = [p.lesson_id for p in LessonProgress.query.filter_by(user_id=current_user.id, completed=True).all()]
    return render_template("course_detail.html", course=course, enrolled=enrolled, progress_ids=progress_ids)

@app.route("/enroll/<int:course_id>", methods=["POST"])
@login_required
def enroll(course_id):
    course = Course.query.get_or_404(course_id)
    if not Enrollment.query.filter_by(user_id=current_user.id, course_id=course.id).first():
        db.session.add(Enrollment(user_id=current_user.id, course_id=course.id))
        db.session.commit()
    flash(f"{course.title} selected. Your course practice lab is ready.", "success")
    return redirect(url_for("coding_lab", course_id=course.id))

@app.route("/lesson/<int:lesson_id>")
@login_required
def lesson(lesson_id):
    item = Lesson.query.get_or_404(lesson_id)
    enrolled = Enrollment.query.filter_by(user_id=current_user.id, course_id=item.course_id).first()
    if current_user.role != "admin" and not enrolled:
        flash("Enroll in this course to access its lessons.", "warning")
        return redirect(url_for("course_detail", course_id=item.course_id))
    return render_template("lesson.html", lesson=item)

@app.route("/lesson/<int:lesson_id>/complete", methods=["POST"])
@login_required
def complete_lesson(lesson_id):
    item = Lesson.query.get_or_404(lesson_id)
    progress = LessonProgress.query.filter_by(user_id=current_user.id, lesson_id=lesson_id).first()
    if not progress:
        progress = LessonProgress(user_id=current_user.id, lesson_id=lesson_id, completed=True)
        db.session.add(progress)
    else:
        progress.completed = True
    db.session.commit()
    count = LessonProgress.query.filter_by(user_id=current_user.id, completed=True).count()
    if count >= 1:
        award_badge(current_user.id, "First Lesson Completed")
    flash("Lesson marked as completed.", "success")
    return redirect(url_for("course_detail", course_id=item.course_id))

@app.route("/quizzes")
@login_required
def quizzes():
    return render_template("quizzes.html", quizzes=Quiz.query.all())

@app.route("/quiz/<int:quiz_id>", methods=["GET", "POST"])
@login_required
def take_quiz(quiz_id):
    quiz = Quiz.query.get_or_404(quiz_id)
    if request.method == "POST":
        score = 0
        for q in quiz.questions:
            if request.form.get(str(q.id), "").upper() == q.answer.upper():
                score += 1
        result = QuizResult(user_id=current_user.id, quiz_id=quiz.id, score=score, total=len(quiz.questions))
        db.session.add(result)
        db.session.commit()
        if score == len(quiz.questions) and len(quiz.questions):
            award_badge(current_user.id, "Perfect Quiz")
        return render_template("quiz_result.html", quiz=quiz, score=score, total=len(quiz.questions))
    return render_template("take_quiz.html", quiz=quiz)

@app.route("/projects")
@login_required
def projects():
    items = Project.query.all()
    submissions = Submission.query.filter_by(user_id=current_user.id).order_by(Submission.created_at.desc()).all()
    return render_template("projects.html", projects=items, submissions=submissions)

@app.route("/project/<int:project_id>/submit", methods=["POST"])
@login_required
def submit_project(project_id):
    Project.query.get_or_404(project_id)
    text = request.form.get("submission_text", "").strip()
    if not text:
        flash("Add a project description or repository link before submitting.", "warning")
    else:
        db.session.add(Submission(user_id=current_user.id, project_id=project_id, submission_text=text))
        db.session.commit()
        award_badge(current_user.id, "First Project Submitted")
        flash("Project submission received.", "success")
    return redirect(url_for("projects"))

@app.route("/achievements")
@login_required
def achievements():
    items = Achievement.query.filter_by(user_id=current_user.id).order_by(Achievement.earned_at.desc()).all()
    return render_template("achievements.html", achievements=items)

@app.route("/analytics")
@login_required
def analytics():
    results = QuizResult.query.filter_by(user_id=current_user.id).order_by(QuizResult.created_at.asc()).all()
    labels = [r.created_at.strftime("%d %b") for r in results]
    scores = [round((r.score / r.total) * 100) if r.total else 0 for r in results]
    enrolled_count = Enrollment.query.filter_by(user_id=current_user.id).count()
    completed = LessonProgress.query.filter_by(user_id=current_user.id, completed=True).count()
    return render_template("analytics.html", labels=labels, scores=scores, enrolled_count=enrolled_count, completed=completed)

# -------------------- AI TUTOR --------------------
@app.route("/tutor")
@login_required
def tutor():
    history = ChatMessage.query.filter_by(user_id=current_user.id).order_by(ChatMessage.created_at.desc()).limit(20).all()
    return render_template("tutor.html", history=list(reversed(history)))

@app.route("/api/tutor", methods=["POST"])
@login_required
def tutor_api():
    data = request.get_json(silent=True) or {}
    message = (data.get("message") or "").strip()
    if not message:
        return jsonify({"error": "Please enter a question."}), 400
    if len(message) > 6000:
        return jsonify({"error": "Please keep your question under 6000 characters."}), 400
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return jsonify({"error": "Groq API key is not configured. Add GROQ_API_KEY to your .env file."}), 503
    try:
        client = Groq(api_key=api_key)
        completion = client.chat.completions.create(
            model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
            messages=[
                {"role": "system", "content": "You are TechBridge AI, a patient programming tutor. Explain concepts for beginners with clear steps and safe, runnable examples. Help with C, Python, Java, HTML, CSS, JavaScript and SQL. When debugging, explain the likely cause and corrected example. Do not claim code was executed unless it actually was. Support Telugu or English according to the student's language."},
                {"role": "user", "content": message}
            ],
            temperature=0.4,
            max_tokens=1200
        )
        answer = completion.choices[0].message.content or "I couldn't generate an answer. Please try again."
        db.session.add(ChatMessage(user_id=current_user.id, message=message, response=answer))
        db.session.commit()
        return jsonify({"answer": answer})
    except Exception as exc:
        app.logger.exception("Groq request failed")
        return jsonify({"error": "The AI service is temporarily unavailable. Check your API key, model name, quota, and internet connection."}), 502

# -------------------- CODING LAB --------------------
@app.route("/coding-lab")
@login_required
def coding_lab():
    enrollments = Enrollment.query.filter_by(user_id=current_user.id).all()
    course_ids = [item.course_id for item in enrollments]
    enrolled_courses = Course.query.filter(Course.id.in_(course_ids)).order_by(Course.title).all() if course_ids else []
    requested_id = request.args.get("course_id", type=int)
    selected_course = next((c for c in enrolled_courses if c.id == requested_id), None) if requested_id else None
    if not selected_course:
        flash("Choose or enroll in a course first. Its Coding Lab will open after selection.", "info")
        return redirect(url_for("courses"))

    problem_bank = {
        "python": [("Grade calculator", "Read five subject marks, calculate the average and print a grade."), ("Even or odd", "Read an integer and check whether it is even or odd."), ("Multiplication table", "Print the multiplication table for a number entered by the user."), ("List statistics", "Find the largest, smallest and sum of five numbers in a list."), ("Functions", "Write a function that returns the sum, difference and product of two numbers.")],
        "c": [("Marks average", "Read five marks into an array and calculate the total and average."), ("Even or odd", "Use if/else to identify whether an integer is even or odd."), ("Multiplication table", "Use a loop to print a multiplication table."), ("Array maximum", "Find the largest value in an integer array."), ("Calculator functions", "Create functions for addition, subtraction, multiplication and division.")],
        "c++": [("Student class", "Create a Student class with name, roll number and marks."), ("Number classification", "Identify whether a number is positive, negative or zero."), ("Array sorting", "Sort a list of numbers in ascending order."), ("Constructor practice", "Create a class constructor to initialize product details."), ("Inheritance", "Create a base Person class and a derived Student class.")],
        "java": [("Student details", "Create a Student class with fields, constructor and display method."), ("Grade calculator", "Read marks and calculate a grade using conditions."), ("Loop practice", "Print a multiplication table using a loop."), ("Array average", "Store marks in an array and calculate their average."), ("Inheritance", "Extend a Person class to create a Student class.")],
        "html": [("Profile page", "Create a semantic profile page with About, Skills and Contact sections."), ("Course cards", "Build three course cards with headings, descriptions and links."), ("Registration form", "Create a form with name, email and password fields."), ("Accessible table", "Create a timetable with proper table headers."), ("Portfolio navigation", "Build navigation links for About, Skills, Projects and Contact.")],
        "css": [("Profile card", "Style a responsive profile card with spacing and typography."), ("Responsive navbar", "Create a navigation bar that adapts to mobile screens."), ("Flexbox gallery", "Arrange six cards in a wrapping Flexbox layout."), ("CSS Grid", "Create a two-column layout that becomes one column on mobile."), ("Button states", "Style normal, hover, focus and disabled button states.")],
        "javascript": [("To-do list", "Add tasks to a list and mark them complete."), ("Calculator", "Build a basic calculator using functions and click events."), ("Form validation", "Check that name and email fields are filled before submitting."), ("Quiz app", "Show a multiple-choice question and check the selected answer."), ("Array search", "Search an array for a value and display its position.")],
        "bootstrap": [("Course cards", "Build course cards using Bootstrap grid and card components."), ("Navbar", "Create a responsive collapsible Bootstrap navigation bar."), ("Contact form", "Build a responsive form using Bootstrap form controls."), ("Dashboard", "Create a dashboard using Bootstrap rows, columns and cards."), ("Alerts", "Display success, warning and information alert messages.")],
        "php": [("Greeting form", "Accept a student's name in a PHP form and display a greeting."), ("Marks calculator", "Calculate total, average and grade from subject marks."), ("Array practice", "Store student names in an array and display them in a loop."), ("Form validation", "Validate required fields on the server."), ("Session basics", "Demonstrate a simple login session and logout.")],
        "sql": [("Create students table", "Create a students table with primary key, name, email and branch."), ("CRUD queries", "Write INSERT, SELECT, UPDATE and DELETE queries."), ("Filtering", "Use WHERE, ORDER BY and LIMIT to filter records."), ("Aggregate queries", "Use COUNT, SUM and AVG to summarize marks."), ("JOIN practice", "Join students and enrollments tables to retrieve related records.")],
        "data structures": [("Array operations", "Insert, update, search and delete array elements."), ("Linked list", "Create and display a singly linked list."), ("Stack", "Implement push, pop and peek operations."), ("Queue", "Implement enqueue and dequeue operations."), ("Searching and sorting", "Implement linear search and bubble sort.")],
        "ui/ux": [("Dashboard wireframe", "Sketch a dashboard with navigation, progress cards and recent activity."), ("User journey", "Map how a student discovers and enrolls in a course."), ("Login screen", "Wireframe a clear and accessible login screen."), ("Mobile layout", "Adapt a desktop course page to a mobile layout."), ("Usability review", "Review a screen for readable text and clear actions.")],
        "figma": [("Login screen", "Create a login screen using frames, text and input components."), ("Course card", "Create a reusable course card component."), ("Auto layout", "Build a profile card using auto layout."), ("Prototype flow", "Link login, dashboard and course screens."), ("Mobile course page", "Design a mobile course detail screen.")],
        "design": [("Course poster", "Design a course poster using typography, contrast and alignment."), ("Color palette", "Create a primary, secondary, background and accent palette."), ("Social graphic", "Design a square announcement graphic with clear hierarchy."), ("Typography layout", "Create heading, subheading and body text styles."), ("Icon set", "Create consistent icons for a student dashboard.")],
        "creative": [("Storyboard", "Plan a short video as a sequence of scenes."), ("Clip arrangement", "Plan how clips should be trimmed and arranged."), ("Photo composition", "Plan a photo using the rule of thirds."), ("Audio planning", "Prepare a checklist for dialogue and background audio."), ("Export checklist", "List suitable video export settings and file naming.")],
        "communication": [("Two-minute tech talk", "Explain a technical topic with an opening, three points and a conclusion."), ("Self introduction", "Prepare a one-minute student self-introduction."), ("Explain a project", "Describe a project's problem, solution, technologies and result."), ("Group discussion", "Prepare relevant points and respectful responses."), ("Professional email", "Draft a polite email asking about an internship.")],
        "developer tools": [("Create repository", "Create a Git repository and add a README."), ("Commit changes", "Make a change and write a clear commit message."), ("Branch practice", "Create a feature branch and merge it into main."), ("GitHub README", "Document setup instructions, features and technologies."), ("Issue tracking", "Write a clear issue with steps and expected result.")]
    }
    lang = selected_course.language.lower()
    practice_tasks = next((items for key, items in problem_bank.items() if key in lang), [
        ("Course fundamentals", f"Summarize the core concepts of {selected_course.title} with examples."),
        ("Practical activity", f"Create a small practical task using {selected_course.language}."),
        ("Problem solving", f"Identify a real-world problem that can be addressed using {selected_course.title}.")
    ])
    return render_template("coding_lab.html", enrolled_courses=enrolled_courses,
                           selected_course=selected_course, practice_tasks=practice_tasks)

# -------------------- ADMIN --------------------
@app.route("/admin")
@admin_required
def admin():
    return render_template(
        "admin.html",
        users=User.query.order_by(User.created_at.desc()).all(),
        courses=Course.query.all(),
        lessons=Lesson.query.all(),
        quizzes=Quiz.query.all(),
        projects=Project.query.all(),
        submissions=Submission.query.order_by(Submission.created_at.desc()).limit(20).all()
    )

@app.route("/admin/course", methods=["POST"])
@admin_required
def admin_add_course():
    course = Course(
        title=request.form.get("title", "").strip(),
        language=request.form.get("language", "").strip(),
        level=request.form.get("level", "Beginner"),
        description=request.form.get("description", "").strip()
    )
    if course.title and course.language and course.description:
        db.session.add(course)
        db.session.commit()
        flash("Course added.", "success")
    else:
        flash("Complete all course fields.", "warning")
    return redirect(url_for("admin"))

@app.route("/admin/lesson", methods=["POST"])
@admin_required
def admin_add_lesson():
    lesson = Lesson(
        course_id=request.form.get("course_id", type=int),
        title=request.form.get("title", "").strip(),
        video_url=request.form.get("video_url", "").strip(),
        content=request.form.get("content", "").strip(),
        order_no=request.form.get("order_no", 1, type=int)
    )
    if lesson.course_id and lesson.title:
        db.session.add(lesson)
        db.session.commit()
        flash("Lesson added.", "success")
    else:
        flash("Choose a course and enter a lesson title.", "warning")
    return redirect(url_for("admin"))

@app.route("/admin/quiz", methods=["POST"])
@admin_required
def admin_add_quiz():
    quiz = Quiz(title=request.form.get("title", "").strip(), topic=request.form.get("topic", "Programming").strip())
    if quiz.title:
        db.session.add(quiz)
        db.session.commit()
        flash("Quiz created. Add questions using the database/admin extension in the next release.", "success")
    else:
        flash("Enter a quiz title.", "warning")
    return redirect(url_for("admin"))

@app.route("/admin/project", methods=["POST"])
@admin_required
def admin_add_project():
    item = Project(title=request.form.get("title", "").strip(), description=request.form.get("description", "").strip(), difficulty=request.form.get("difficulty", "Beginner"))
    if item.title and item.description:
        db.session.add(item)
        db.session.commit()
        flash("Project added.", "success")
    else:
        flash("Enter project title and description.", "warning")
    return redirect(url_for("admin"))

@app.route("/health")
def health():
    return jsonify({"status": "ok", "app": "TechBridge AI"})

# -------------------- CLI SETUP --------------------
@app.cli.command("init-db")
def init_db():
    db.create_all()
    print("Database tables created.")

@app.cli.command("seed")
def seed():
    db.create_all()

    catalog = [
        ("Python Programming", "Python", "Beginner", "Learn Python fundamentals, variables, conditions, loops, functions and practical problem solving.",
         ["Python introduction", "Variables and data types", "Conditions and loops", "Functions and modules"]),
        ("C Programming", "C", "Beginner", "Learn C syntax, data types, operators, conditions, loops, arrays and functions.",
         ["Introduction to C", "Variables and operators", "Conditions and loops", "Arrays and functions"]),
        ("C++ Programming", "C++", "Beginner", "Learn C++ fundamentals, object-oriented programming, classes and standard library basics.",
         ["C++ introduction", "Data types and control flow", "Functions and arrays", "Classes and objects"]),
        ("Java Programming", "Java", "Beginner", "Learn Java syntax, object-oriented concepts, classes, methods and exception handling.",
         ["Java introduction", "Variables and operators", "Conditions and loops", "Classes and objects"]),
        ("HTML", "HTML", "Beginner", "Create well-structured web pages using semantic HTML elements, forms, links and media.",
         ["HTML document structure", "Text, links and images", "Tables and forms", "Semantic HTML"]),
        ("CSS", "CSS", "Beginner", "Style web pages with selectors, colors, typography, Flexbox, Grid and responsive layouts.",
         ["CSS selectors and colors", "Box model and typography", "Flexbox layouts", "Responsive design"]),
        ("JavaScript", "JavaScript", "Beginner", "Build interactive web experiences with JavaScript variables, functions, events and DOM manipulation.",
         ["JavaScript fundamentals", "Conditions, loops and functions", "DOM manipulation", "Events and validation"]),
        ("Bootstrap", "Bootstrap", "Beginner", "Build responsive interfaces using Bootstrap's grid, components, utilities and forms.",
         ["Bootstrap setup", "Grid system", "Components and utilities", "Responsive forms"]),
        ("PHP Programming", "PHP", "Beginner", "Learn server-side PHP, forms, arrays, sessions and database connectivity concepts.",
         ["PHP syntax and variables", "Conditions, loops and arrays", "Forms and validation", "Sessions and database basics"]),
        ("SQL & MySQL", "SQL / MySQL", "Intermediate", "Work with relational databases using SQL queries, joins, constraints and data modelling.",
         ["Database and table basics", "SELECT, INSERT, UPDATE and DELETE", "Filtering and joins", "Keys and relationships"]),
        ("Data Structures", "C / Python", "Intermediate", "Understand arrays, linked lists, stacks, queues, trees and searching and sorting concepts.",
         ["Arrays and strings", "Linked lists", "Stacks and queues", "Searching and sorting"]),
        ("UI/UX Design", "UI/UX", "Beginner", "Learn user research, wireframes, visual hierarchy, usability and interface design fundamentals.",
         ["UI and UX fundamentals", "User flows and wireframes", "Visual hierarchy", "Usability testing"]),
        ("Figma Design", "Figma", "Beginner", "Create wireframes and interface prototypes using frames, components, auto layout and collaboration.",
         ["Figma workspace", "Frames and components", "Auto layout", "Interactive prototypes"]),
        ("Graphic Design", "Design", "Beginner", "Explore layout, typography, color theory and visual communication for digital designs.",
         ["Design principles", "Color and typography", "Layouts and composition", "Create a poster"]),
        ("Video Editing", "Creative", "Beginner", "Learn editing workflow, timelines, transitions, audio basics and export concepts.",
         ["Editing workspace", "Timeline and trimming", "Transitions and audio", "Export settings"]),
        ("Photography", "Creative", "Beginner", "Learn composition, lighting, camera settings and visual storytelling.",
         ["Camera and exposure basics", "Composition techniques", "Lighting fundamentals", "Photo storytelling"]),
        ("Public Speaking", "Communication", "Beginner", "Build confidence in presentations, speech structure, audience awareness and delivery.",
         ["Plan a clear speech", "Structure an introduction and conclusion", "Voice and body-language basics", "Presentation practice"]),
        ("English Communication", "Communication", "Beginner", "Improve everyday English communication, vocabulary, listening and speaking skills.",
         ["Everyday vocabulary", "Sentence building", "Listening and conversation", "Professional communication"]),
        ("Git & GitHub", "Developer Tools", "Beginner", "Learn version control, repositories, commits, branches and collaboration workflows.",
         ["Version control basics", "Repositories and commits", "Branches and merging", "GitHub collaboration"]),
    ]

    added_courses = 0
    added_lessons = 0
    for title, language, level, description, lesson_titles in catalog:
        course = Course.query.filter_by(title=title).first()
        if not course:
            course = Course(title=title, language=language, level=level, description=description)
            db.session.add(course)
            db.session.flush()
            added_courses += 1

        if not Lesson.query.filter_by(course_id=course.id).first():
            lesson_rows = [
                Lesson(
                    course_id=course.id,
                    title=lesson_title,
                    content=f"{lesson_title}. Study the key concepts, review examples, and practise what you learned in the {title} course.",
                    order_no=index
                )
                for index, lesson_title in enumerate(lesson_titles, start=1)
            ]
            db.session.add_all(lesson_rows)
            added_lessons += len(lesson_rows)

    if not Quiz.query.first():
        qz = Quiz(title="Python Basics Quiz", topic="Python")
        db.session.add(qz)
        db.session.flush()
        db.session.add_all([
            Question(quiz_id=qz.id, question="Which keyword defines a function in Python?", option_a="func", option_b="def", option_c="function", option_d="define", answer="B", explanation="Python uses the def keyword to define functions."),
            Question(quiz_id=qz.id, question="Which data type stores True or False?", option_a="str", option_b="int", option_c="bool", option_d="list", answer="C", explanation="The bool type represents True or False."),
            Question(quiz_id=qz.id, question="What does len() return?", option_a="Length", option_b="Type", option_c="Value", option_d="Index", answer="A", explanation="len() returns the number of items in a sequence.")
        ])

    if not Project.query.first():
        db.session.add_all([
            Project(title="Personal Portfolio", description="Create a responsive portfolio with About, Skills, Projects and Contact sections.", difficulty="Beginner"),
            Project(title="Student Marks Manager", description="Build a Python and SQL application to store marks and calculate results.", difficulty="Intermediate"),
            Project(title="Task Tracker", description="Create a task management application with add, edit, complete and filter features.", difficulty="Intermediate")
        ])

    db.session.commit()
    print(f"Catalog ready. Added {added_courses} courses and {added_lessons} lessons. Existing courses and student enrollments were preserved.")


@app.cli.command("create-admin")
def create_admin():
    db.create_all()
    email = os.getenv("ADMIN_EMAIL", "admin@techbridge.local")
    password = os.getenv("ADMIN_PASSWORD")
    if not password:
        print("Set ADMIN_PASSWORD in .env before running flask create-admin.")
        return
    user = User.query.filter_by(email=email).first()
    if not user:
        user = User(name="TechBridge Admin", email=email, role="admin")
        user.set_password(password)
        db.session.add(user)
    else:
        user.role = "admin"
        user.set_password(password)
    db.session.commit()
    print(f"Admin account ready: {email}")

if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG", "0") == "1")
