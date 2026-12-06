# PRIORITY AI – Intelligent Personal Decision & Task Prioritization System

An AI-powered academic decision-making assistant for college students built with **Python**, **SQLite**, and a modern **Dark Navy, Purple & White** web dashboard.

## Features
- **Main Dashboard**: Real-time counts (Total, Completed, Pending, Overdue), Today's AI Priorities, Weekly Productivity Graph, Upcoming Deadlines with Buffer Intelligence, and AI Daily Recommendations.
- **10 Core Decision Intelligence Modules**:
  1. AI Decision Impact Simulator (before/after workload & deadline pressure chart)
  2. Hidden Task Dependency Detector (implicit workflow chain discovery + 1-click linking)
  3. Personal Productivity Pattern Predictor (learns from completed task actual vs. estimated times)
  4. Unexpected Event Recovery Planner (reorganizes remaining schedule after interruptions)
  5. Task Readiness Detector (notes, docs, materials, and prerequisite readiness score)
  6. Repeated Delay Pattern Analyzer (spots procrastination loops and suggests fixes)
  7. Priority Conflict Resolver (side-by-side comparison & winner verdict)
  8. Deadline Buffer Intelligence (personal safety target dates earlier than official deadlines)
  9. What-If Schedule Simulator (preview adding tasks or shifting capacity before committing)
  10. Priority Confidence Indicator (confidence % + missing task info diagnostics)
- **Task Management**: Full CRUD, progress tracking, readiness checklists, prerequisites, postpone with reason, and completion time logging.
- **AI Assistant Chat**: Natural-language explanations grounded in real SQLite tasks (supports built-in Python Decision Engine out-of-the-box + optional Gemini/OpenAI API key).
- **Zero Fake Statistics & Explicit Demo Mode**: Starts clean at 0 tasks; sample college data is isolated behind an explicit Demo Mode toggle.

## Running on Localhost
```bash
python server.py
```
Then open **http://127.0.0.1:8000** in your browser.

*(Optional FastAPI mode if `pip install -r requirements.txt` is installed: `uvicorn app:app --host 127.0.0.1 --port 8000`)*

## Running Tests
```bash
python -m unittest -v test_app.py
```
