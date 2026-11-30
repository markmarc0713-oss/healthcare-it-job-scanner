import os, re, csv, sys, json, time, random, subprocess
from datetime import datetime
import requests
from playwright.sync_api import sync_playwright

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE_DIR)

with open("targets.json", "r", encoding="utf-8") as f:
    CONFIG = json.load(f)

with open("blacklist.json", "r", encoding="utf-8") as f:
    BL_DATA = json.load(f)
NON_IT_OR_SENIOR_WORDS = [w.lower() for group in BL_DATA.values() for w in group]

PROFILE_FILE = "profile.json" if os.path.exists("profile.json") else "profile.example.json"
with open(PROFILE_FILE, "r", encoding="utf-8") as f:
    PROFILE = json.load(f)

WORKDAY_TARGETS = []
for row in CONFIG["workday"]:
    name, tenant, wd, site = row.split("|")
    domain = f"{tenant}.{wd}.myworkday" + "jobs.com"
    WORKDAY_TARGETS.append({
        "name": name,
        "domain": domain,
        "api_path": f"/wday/cxs/{tenant}/{site}",
        "api_base": "https://" + f"{domain}/wday/cxs/{tenant}/{site}",
        "web_base": "https://" + f"{domain}/en-US/{site}"
    })

GENERIC_WEB_TARGETS = []
for row in CONFIG["generic"]:
    name, path = row.split("|", 1)
    GENERIC_WEB_TARGETS.append({
        "name": name,
        "search_url": "https://" + path.replace("[DOT]", ".")
    })

FALLBACK_KEYWORDS = PROFILE.get("fallback_keywords", [
    "hl7", "fhir", "mirth", "interface", "interoperability",
    "bridges", "application analyst", "systems analyst", "system admin", "it analyst"
])

HISTORY_FILE = "seen_jobs.json"
CSV_FILE = "all_matched.csv"
LOG_FILE = "run.log"
OLLAMA_HOST = PROFILE.get("ollama_host", "http://localhost:11434")
OLLAMA_URL = OLLAMA_HOST + "/api/generate"
LOCAL_MODEL = PROFILE.get("ollama_model", "qwen2.5:14b")

def ensure_ollama_running():
    try:
        if requests.get(OLLAMA_HOST, timeout=3).status_code == 200:
            print(f"[OK] Local Ollama ({LOCAL_MODEL}) GPU engine online. Loaded {len(NON_IT_OR_SENIOR_WORDS)} blacklist terms.")
            return
    except Exception:
        pass
    print("[WARN] Ollama is not running. Starting background Ollama service...")
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    subprocess.Popen(["ollama", "serve"], creationflags=flags)
    for _ in range(10):
        time.sleep(2)
        try:
            if requests.get(OLLAMA_HOST, timeout=2).status_code == 200:
                print(f"[OK] Ollama LLM service started. Loaded {len(NON_IT_OR_SENIOR_WORDS)} blacklist terms.")
                return
        except Exception:
            pass

def load_history():
    return json.load(open(HISTORY_FILE, "r", encoding="utf-8")) if os.path.exists(HISTORY_FILE) else []

def save_history(seen_list):
    json.dump(seen_list[-15000:], open(HISTORY_FILE, "w", encoding="utf-8"), indent=2)

def write_log(text):
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {text}\n")

def clean_html(raw_html):
    return re.sub(r'\s+', ' ', re.sub(r'\x3c[^\x3e]+\x3e', ' ', raw_html)).strip()

def append_to_csv(matched_jobs):
    if not matched_jobs:
        return
    today = datetime.now().strftime("%Y-%m-%d")
    for target_csv in (CSV_FILE, "all_matched_backup.csv"):
        try:
            file_exists = os.path.exists(target_csv)
            with open(target_csv, "a", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                if not file_exists:
                    writer.writerow([
                        "Date Found", "Organization", "Job Title", "Role Track",
                        "Work Mode", "Location", "AI Summary", "Direct Apply URL", "Application Status"
                    ])
                for j in matched_jobs:
                    ai = j["ai"]
                    writer.writerow([
                        today, j["hospital"], j["title"],
                        ai.get("role_type", ""), ai.get("work_mode", ""),
                        j["location"], ai.get("summary_en", ""), j["link"], "Pending"
                    ])
            if target_csv != CSV_FILE:
                print("  [NOTE] all_matched.csv is open in Excel; saved safely to all_matched_backup.csv.")
            break
        except PermissionError:
            continue


def analyze_jd_semantically(title, location, jd_text):
    clean_jd = clean_html(jd_text)[:4500]
    lower_jd = clean_jd.lower()
    if len(clean_jd) < 600 or "security verification" in lower_jd or "malicious bots" in lower_jd or "sign in to apply" in lower_jd:
        return {"pass": False}

    prompt = f"""
You are a healthcare IT career advisor. Analyze this Job Description for the following candidate profile:
- Candidate Background: {PROFILE['candidate_summary']}
- Target Locations: {PROFILE['target_locations']}
- Excluded Locations (set "pass": false): {PROFILE['excluded_locations']}
- Target Roles: {PROFILE['target_roles']}
- Hard Dealbreakers (set "pass": false): {PROFILE['dealbreakers']}

CRITICAL RULES:
1. First verify this text is ONE real, specific job posting with responsibilities and qualifications. If it is a general career menu, search filter page, login page, or legal notice, set "pass": false immediately.
2. Strictly enforce the Target Locations, Excluded Locations, and Hard Dealbreakers above.

Title: {title} | Location: {location}
JD: {clean_jd}

Respond ONLY in valid JSON:
{{"pass": true, "role_type": "Interface / Clinical App / General IT Support", "work_mode": "On-site / Hybrid / Remote / Unspecified", "exp_quote": "exact quote on experience", "cert_quote": "exact quote on certification", "highlight_quote": "key highlight quote", "summary_en": "One concise English sentence summarizing fit, highlights, and eligibility"}}
"""
    try:
        res = requests.post(
            OLLAMA_URL,
            json={"model": LOCAL_MODEL, "prompt": prompt, "stream": False, "format": "json"},
            timeout=90
        )
        if res.status_code == 200:
            return json.loads(res.json().get("response", "{}"))
    except Exception:
        pass
    if any(kw in title.lower() for kw in FALLBACK_KEYWORDS):
        return {
            "pass": True, "role_type": "Keyword Fallback", "work_mode": "Check URL",
            "exp_quote": "LLM timeout fallback", "cert_quote": "-", "highlight_quote": title,
            "summary_en": "Ollama did not respond; retained automatically via core IT title keyword match."
        }
    return {"pass": False}


def run_workday_engine(seen_set, seen_list, matched_jobs, redirected_web_targets):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
        for target in WORKDAY_TARGETS:
            print(f"[Engine A - Workday] Scanning {target['name']}...")
            page = context.new_page()
            try:
                page.goto(target["web_base"], timeout=22000, wait_until="domcontentloaded")
                page.wait_for_timeout(2500)
                final_url = page.url
                for p_idx in range(25):
                    data = page.evaluate("""async ([apiPath, offset]) => {
                        try {
                            const r = await fetch(apiPath + '/jobs', {
                                method: 'POST',
                                headers: {'Content-Type': 'application/json', 'Accept': 'application/json'},
                                body: JSON.stringify({appliedFacets: {}, limit: 20, offset: offset, searchText: ""})
                            });
                            if (!r.ok) return {status: r.status, jobs: []};
                            const j = await r.json();
                            return {status: 200, jobs: j.jobPostings || []};
                        } catch (e) { return {status: 0, jobs: []}; }
                    }""", [target["api_path"], p_idx * 20])
                    if data.get("status") != 200:
                        if p_idx == 0:
                            print(f"  [REDIRECT -> Web] Status {data.get('status')} on {target['name']}, routing {final_url} to Engine B...")
                            redirected_web_targets.append({"name": target["name"], "search_url": final_url})
                        break
                    batch = data.get("jobs", [])
                    if not batch:
                        break
                    seen_in_batch = 0
                    for post in batch:
                        ext_path = post.get("externalPath", "")
                        job_id = f"{target['name']}_{ext_path}"
                        if job_id in seen_set:
                            seen_in_batch += 1
                            continue
                        seen_set.add(job_id)
                        seen_list.append(job_id)
                        title = post.get("title", "")
                        location = post.get("locationsText", "See Portal")
                        if any(bad in title.lower() for bad in NON_IT_OR_SENIOR_WORDS):
                            continue
                        print(f"  [14B Review] {title}")
                        jd_text = ""
                        for _ in range(2):
                            jd_text = page.evaluate("""async ([apiPath, ext]) => {
                                try {
                                    const r = await fetch(apiPath + ext, {headers: {'Accept': 'application/json'}});
                                    if (!r.ok) return "";
                                    const j = await r.json();
                                    return (j.jobPostingInfo && j.jobPostingInfo.jobDescription) || "";
                                } catch (e) { return ""; }
                            }""", [target["api_path"], ext_path])
                            if jd_text:
                                break
                            page.wait_for_timeout(1200)
                        ai_res = analyze_jd_semantically(title, location, jd_text)
                        if ai_res.get("pass", False):
                            print(f"    [MATCHED] {title} ({location})")
                            job_record = {"hospital": target["name"], "title": title, "location": location, "link": target["web_base"] + ext_path, "ai": ai_res}
                            matched_jobs.append(job_record)
                            append_to_csv([job_record])
                    if seen_in_batch >= 15 or len(batch) < 20:
                        break
                    page.wait_for_timeout(random.randint(400, 900))
            except Exception as e:
                write_log(f"Workday error {target['name']}: {e}")
            finally:
                page.close()
                save_history(seen_list)
        browser.close()


def run_generic_web_engine(seen_set, seen_list, matched_jobs, all_web_targets):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
        for target in all_web_targets:
            print(f"[Engine B - Web] Scanning {target['name']}...")
            page = context.new_page()
            try:
                page.goto(target["search_url"], timeout=22000, wait_until="domcontentloaded")
                try:
                    page.wait_for_load_state("networkidle", timeout=7000)
                except Exception:
                    pass
                page.evaluate("window.scrollBy(0, 2000)")
                page.wait_for_timeout(4500)
                links = page.evaluate("""() => Array.from(document.querySelectorAll('a')).map(a => ({ text: a.innerText.trim(), href: a.href })).filter(i => i.text.length > 8 && i.text.length < 100 && !/\\(\\d[\\d,]*\\)$/.test(i.text) && !i.href.includes('/login') && !i.href.includes('/jobs/in/') && (i.href.includes('/job/') || i.href.includes('/jobs/') || i.href.includes('jobdetail') || i.href.includes('JobOpeningId') || i.href.includes('posting') || i.href.includes('req')))""")
                for item in links[:80]:
                    job_id = f"{target['name']}_{item['href']}"
                    if job_id in seen_set:
                        continue
                    seen_set.add(job_id)
                    seen_list.append(job_id)
                    title = item["text"]
                    if any(bad in title.lower() for bad in NON_IT_OR_SENIOR_WORDS):
                        continue
                    print(f"  [Detail & 14B Review] {title}")
                    dp = context.new_page()
                    try:
                        dp.goto(item["href"], timeout=15000, wait_until="domcontentloaded")
                        dp.wait_for_timeout(1800)
                        jd_text = dp.inner_text("body")
                    except Exception:
                        jd_text = ""
                    finally:
                        dp.close()
                    ai_res = analyze_jd_semantically(title, "See Details", jd_text)
                    if ai_res.get("pass", False):
                        print(f"    [MATCHED] {title}")
                        job_record = {"hospital": target["name"], "title": title, "location": "See Details", "link": item["href"], "ai": ai_res}
                        matched_jobs.append(job_record)
                        append_to_csv([job_record])
            except Exception as e:
                write_log(f"Generic web error {target['name']}: {e}")
            finally:
                page.close()
                save_history(seen_list)
        browser.close()

def save_and_open_report(matched_jobs):
    if not matched_jobs:
        print("Scan complete. No new high-match positions found in this run.")
        return
    today_str = datetime.now().strftime("%Y-%m-%d_%H%M")
    filename = f"Matched_Jobs_{today_str}.txt"
    lines = [
        f"=== Local 14B LLM Healthcare IT Job Report ({today_str}) ===",
        f"Found {len(matched_jobs)} new matching opportunities (Saved in real-time to all_matched.csv):\n"
    ]
    for idx, j in enumerate(matched_jobs, 1):
        ai = j["ai"]
        lines.append(f"[{idx}] {j['hospital']} — {j['title']} ({j['location']}) | {ai.get('role_type','')} | {ai.get('work_mode','')}")
        lines.append("    AI Summary : " + str(ai.get("summary_en", "")))
        lines.append("    Highlights : " + str(ai.get("highlight_quote", "")))
        lines.append("    Experience : " + str(ai.get("exp_quote", "")))
        lines.append("    Cert Rules : " + str(ai.get("cert_quote", "")))
        lines.append("    Apply Link : " + str(j["link"]) + "\n")
    with open(filename, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"[DONE] Report generated: {filename}")
    if sys.platform == "win32":
        try:
            os.startfile(filename)
        except Exception:
            pass

if __name__ == "__main__":
    ensure_ollama_running()
    seen_list = load_history()
    seen_set = set(seen_list)
    matched_jobs = []
    redirected_web_targets = []
    try:
        run_workday_engine(seen_set, seen_list, matched_jobs, redirected_web_targets)
        all_web_targets = redirected_web_targets + GENERIC_WEB_TARGETS
        run_generic_web_engine(seen_set, seen_list, matched_jobs, all_web_targets)
    except KeyboardInterrupt:
        print("\n[STOPPED] Scan interrupted by user. Saving progress and partial report...")
    finally:
        save_history(seen_list)
        write_log(f"Dual-engine scan finished. New matched jobs: {len(matched_jobs)}.")
        save_and_open_report(matched_jobs)
