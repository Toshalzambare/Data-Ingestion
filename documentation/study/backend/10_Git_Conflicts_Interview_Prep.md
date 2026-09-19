# Backend Phase 12: Git Conflicts & Collaboration (Interview Prep)

Interviewers love to ask "Tell me about a time you had a Git conflict and how you solved it." This tests if you actually have experience working on a team, rather than just coding solo. 

Here are 3 highly realistic, project-specific examples of Git conflicts that would occur in a backend architecture like ours (FastAPI + SQLAlchemy + Alembic), and exactly how to solve them.

---

## Example 1: The Alembic Migration "Two Heads" Conflict (Most Common)

When multiple developers are working on database models, this is guaranteed to happen.

**The Scenario:**
*   **Developer A** gets a ticket to add a `user_tier` column to `models.py`. They run `alembic revision --autogenerate`, which creates a migration script (e.g., `1111_add_user_tier.py`). They merge this to the `main` branch.
*   **Developer B** (on their own branch) gets a ticket to add a `last_login_date` column to `models.py`. They run `alembic revision` and generate `2222_add_last_login.py`. 
*   Developer B merges their branch to `main`. 

**The Conflict:**
There is NO text conflict in Git. The merge succeeds. However, when the server tries to deploy and runs `alembic upgrade head`, the database crashes. 
Why? Alembic relies on a single chain of history (every script has a `down_revision` pointing to the previous script). Because both developers branched off the exact same starting point, both scripts claim to be the "head" (the latest version). Alembic doesn't know which one to run first.

**How to Solve It:**
1.  **Option 1 (The easy way):** Developer B runs `alembic merge 1111 2222`. Alembic will generate a brand new, empty migration script (`3333_merge.py`) that simply tells the database "run both 1111 and 2222, then point to 3333 as the new head."
2.  **Option 2 (The clean way):** Developer B opens their `2222` script and manually changes the `down_revision = '0000'` line to point to Developer A's script: `down_revision = '1111'`. This forces the migrations into a single straight line.

---

## Example 2: The Routing "Text Overlap" Conflict (`main.py`)

This is your classic, standard Git text conflict.

**The Scenario:**
*   In `main.py`, line 50 is where all the FastAPI routers are included (`app.include_router(auth_router)`).
*   **Developer A** builds the Google Drive integration and adds `app.include_router(google_router)` on line 51.
*   **Developer B** builds the OneDrive integration and adds `app.include_router(onedrive_router)` on line 51.
*   Developer A pushes to `main`. When Developer B tries to pull or merge, Git throws a `Merge conflict in main.py`.

**The Conflict:**
Git stops the merge and inserts ugly markers into the code because two people tried to type on the exact same line.
```python
app.include_router(auth_router)
<<<<<<< HEAD
app.include_router(google_router)
=======
app.include_router(onedrive_router)
>>>>>>> feature-onedrive
```

**How to Solve It:**
You cannot run the code while these markers exist.
1. Open the file in an IDE (like VS Code).
2. Delete the `<<<<<<< HEAD`, `=======`, and `>>>>>>>` markers.
3. Keep *both* lines of code, because the app needs both routers.
4. The final code looks like this:
```python
app.include_router(auth_router)
app.include_router(google_router)
app.include_router(onedrive_router)
```
5. Run `git add main.py` and `git commit` to finalize the merge.

---

## Example 3: The "Silent Semantic" Conflict (The Dangerous One)

This tests your deep knowledge of Python Architecture (specifically the Factory Pattern used in `llm_services.py`).

**The Scenario:**
*   We have an Abstract Base Class called `LLMProvider` that all AI models must follow.
*   **Developer A** decides the app needs to support streaming. They add a new required method to the Abstract Base Class: `@abstractmethod def generate_stream(): pass`. They update the OpenAI and Anthropic classes to support this, and push to `main`.
*   **Developer B** is on a separate branch building a new `MistralProvider` class. They don't know Developer A added a new rule. They finish the Mistral code and push to `main`.

**The Conflict:**
Git says **"Merge Successful!"** There are no overlapping text lines. Git thinks everything is perfectly fine.
However, the moment you run the server and try to use Mistral, Python throws a massive error: `TypeError: Can't instantiate abstract class MistralProvider with abstract methods generate_stream`. 
Because Developer B didn't write a `generate_stream` function, the app crashes at runtime. This is a *Semantic Conflict* (logical conflict), not a text conflict.

**How to Solve It:**
1.  **Prevention:** This is why we have CI/CD pipelines (GitHub Actions) and Unit Tests. The pipeline would try to boot the server, catch the `TypeError`, and block Developer B from merging.
2.  **Resolution:** Developer B needs to run `git fetch` and `git rebase origin/main` to pull Developer A's new rules into their local branch. Then, Developer B must write the `generate_stream` function inside their `MistralProvider` class to satisfy the new architectural rule, and push again.
