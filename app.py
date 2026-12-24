import csv
import hmac
import io
import uuid

import streamlit as st
from PIL import Image, UnidentifiedImageError
from supabase import create_client

try:
    from deep_translator import GoogleTranslator
except ImportError:
    GoogleTranslator = None

st.set_page_config(page_title="Sandu Sena Family", page_icon="🌳", layout="wide")

# Keep privileged credentials exclusively in Streamlit secrets.
for required in ("SUPABASE_URL", "SUPABASE_KEY", "ADMIN_PASSWORD"):
    if not st.secrets.get(required):
        st.error(f"Missing Streamlit secret: {required}")
        st.stop()

if not st.session_state.get("authenticated", False):
    st.title("🌳 Sandu Sena | Family Heritage")
    st.caption("💻 Developed & Designed by Rafiq Shaikh")
    with st.form("login"):
        password = st.text_input("Family access password", type="password")
        submit = st.form_submit_button("Sign in")
    if submit:
        if hmac.compare_digest(password, str(st.secrets["ADMIN_PASSWORD"])):
            st.session_state["authenticated"] = True
            st.rerun()
        else:
            st.error("Incorrect password")
    st.stop()
st.sidebar.caption("💻 Developed by Rafiq Shaikh")
if st.sidebar.button("Sign out"):
    st.session_state["authenticated"] = False
    st.rerun()

# SUPABASE_KEY must be a server-side secret/service_role key, never a publishable key
# with unrestricted anonymous policies. This simple shared-password model is for
# a small trusted group only. Use individual authentication for broader access.
sb = create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])
BUCKET = "family-photos"  # Create a PRIVATE bucket in Supabase Storage.

language = st.sidebar.selectbox("🌐 View language / भाषा", ["English", "हिंदी", "मराठी"])
lang = {"English": "en", "हिंदी": "hi", "मराठी": "mr"}[language]

@st.cache_data(ttl=86400, show_spinner=False, max_entries=25000)
def translate_google(text, target):
    text = str(text or "")
    if not text.strip() or target == "en" or GoogleTranslator is None:
        return text
    try:
        translator = GoogleTranslator(source="auto", target=target)
        paragraphs = []
        for paragraph in text.split("\n"):
            if not paragraph.strip():
                paragraphs.append(paragraph)
                continue
            chunks = []
            remaining = paragraph
            while remaining:
                if len(remaining) <= 3000:
                    chunk, remaining = remaining, ""
                else:
                    cut = remaining.rfind(" ", 0, 3000)
                    if cut < 500:
                        cut = 3000
                    chunk, remaining = remaining[:cut], remaining[cut:].lstrip()
                chunks.append(translator.translate(chunk) or chunk)
            paragraphs.append(" ".join(chunks))
        return "\n".join(paragraphs)
    except Exception:
        return text

def v(text):
    return translate_google(text, lang)

def vname(person):
    return v(person["name"])

def dot_escape(text):
    return str(text).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")

def fetch_all(table, ordering):
    result = []
    offset = 0
    while True:
        query = sb.table(table).select("*")
        for col in ordering:
            query = query.order(col)
        batch = query.range(offset, offset + 499).execute().data or []
        result.extend(batch)
        if len(batch) < 500:
            break
        offset += 500
    return result

def all_data():
    return fetch_all("people", ["id"]), fetch_all("links", ["kind", "a", "b"])

def follows(start, target, edges):
    todo, seen = [start], set()
    while todo:
        current = todo.pop()
        if current == target:
            return True
        if current in seen:
            continue
        seen.add(current)
        todo.extend(b for a, b in edges if a == current)
    return False

def graph(people, links, focused=None):
    nodes = {p["id"] for p in people}
    if focused:
        nodes = {focused}
        for link in links:
            if focused in (link["a"], link["b"]):
                nodes.update((link["a"], link["b"]))
    lines = [
        "digraph G {", "rankdir=TB;",
        'graph [bgcolor="transparent", nodesep=0.45, ranksep=0.7];',
        'node [shape=box,style="rounded,filled",fontname="Arial",fillcolor="#e6f3f2",color="#167a7f"];',
        'edge [color="#64748b",fontname="Arial"];',
    ]
    for p in people:
        if p["id"] in nodes:
            color = "#fff0e4" if p["status"] == "Deceased" else "#e6f3f2"
            lines.append(f'"{dot_escape(p["id"])}" [label="{dot_escape(vname(p))}",fillcolor="{color}"];')
    for link in links:
        a, b, kind = link["a"], link["b"], link["kind"]
        if a in nodes and b in nodes:
            if kind == "parent":
                lines.append(f'"{dot_escape(a)}" -> "{dot_escape(b)}" [label="{dot_escape(v("parent"))}"];')
            else:
                lines.append(f'"{dot_escape(a)}" -> "{dot_escape(b)}" [style=dashed,dir=none,constraint=false,label="{dot_escape(v(kind))}"];')
    return "\n".join(lines + ["}"])

def relationship_label(link, by_id):
    a, b = by_id[link["a"]]["name"], by_id[link["b"]]["name"]
    if link["kind"] == "parent":
        role = link.get("parent_role") or "Unspecified parent"
        return f'{a} [{link["a"]}] → {b} [{link["b"]}] ({role.title()} → Child)'
    return f'{a} [{link["a"]}] ↔ {b} [{link["b"]}] ({link["kind"].title()})'

def upload_photo(image, person_id):
    raw = image.getvalue()
    preview = Image.open(io.BytesIO(raw))
    preview.verify()
    converted = Image.open(io.BytesIO(raw)).convert("RGB")
    converted.thumbnail((1200, 1200))
    output = io.BytesIO()
    converted.save(output, format="JPEG", quality=85)
    filename = f"{person_id}_{uuid.uuid4().hex[:12]}.jpg"
    sb.storage.from_(BUCKET).upload(
        path=filename, file=output.getvalue(),
        file_options={"content-type": "image/jpeg", "upsert": "false"},
    )
    return filename

def show_photo(filename):
    if not filename:
        st.text(v("No photograph"))
        return
    try:
        raw = sb.storage.from_(BUCKET).download(filename)
        st.image(raw, width=170)
    except Exception:
        st.caption(v("Photograph unavailable"))

def mutation_success(message):
    st.session_state["notice"] = message
    st.rerun()

try:
    people, links = all_data()
except Exception as exc:
    st.error("Could not load Supabase records. Check tables, permissions and secrets.")
    st.exception(exc)
    st.stop()

by_id = {p["id"]: p for p in people}
labels = {f'{p["name"]} [{p["id"]}]': p["id"] for p in people}
label_list = list(labels)
st.title("🌳 Sandu Sena | Family Heritage")
st.caption("Family records are stored in Supabase. Unverified details remain pending.")
if "notice" in st.session_state:
    st.success(st.session_state.pop("notice"))

page = st.sidebar.radio("Menu", [
    "Family Tree", "Find a Person", "Add Member", "Link Relatives",
    "Unlink Relatives", "Edit Member / Photo", "Delete Member",
    "Export CSV", "Pending Details",
])

if page == "Family Tree":
    c1, c2, c3 = st.columns(3)
    c1.metric(v("Members"), len(people))
    c2.metric(v("Parent-child links"), sum(l["kind"] == "parent" for l in links))
    c3.metric(v("Marriages"), sum(l["kind"] == "spouse" for l in links))
    selected = st.selectbox(
        v("View family"), ["Entire family"] + label_list,
        format_func=lambda s: v("Entire family") if s == "Entire family" else f'{vname(by_id[labels[s]])} [{labels[s]}]',
    )
    if people:
        st.graphviz_chart(graph(people, links, labels[selected] if selected != "Entire family" else None), use_container_width=True)
    else:
        st.info("No members yet. Use Add Member to start the family tree.")
    st.markdown("**" + v("Legend:") + "** " + v("Solid arrow = parent → child; dashed = marriage or sibling relationship."))
    st.info(v("Missing wife names and unspecified maternal links have not been invented."))

elif page == "Find a Person":
    q = st.text_input(v("Search name, profession, or family branch"))
    matches = [p for p in people if q.casefold() in
               (p["name"] + " " + p["profession"] + " " + p["branch"]).casefold()
               or (q and lang != "en" and q.casefold() in vname(p).casefold())]
    st.write(f'{len(matches)} {v("matches")}')
    for p in matches:
        with st.expander(f'{vname(p)} ({p["id"]})', expanded=len(matches) == 1):
            c1, c2 = st.columns([1, 3])
            with c1:
                show_photo(p["photo"])
            with c2:
                for title, value in [
                    ("Branch:", p["branch"] or "Unknown"),
                    ("Profession:", p["profession"] or "Not recorded"),
                    ("Biography:", p["bio"] or "Not recorded"),
                    ("Birth year:", p["birth_year"] or "Unknown"),
                    ("Life status:", p["status"]),
                ]:
                    st.write(f'**{v(title)}**', v(value))
                if p["status"] == "Deceased":
                    st.info("🤲 " + v("May Allah grant them Jannat. Ameen."))
                parents = [l for l in links if l["kind"] == "parent" and l["b"] == p["id"]]
                fathers = [vname(by_id[l["a"]]) for l in parents if l["parent_role"] == "father"]
                mothers = [vname(by_id[l["a"]]) for l in parents if l["parent_role"] == "mother"]
                children = [vname(by_id[l["b"]]) for l in links if l["kind"] == "parent" and l["a"] == p["id"]]
                spouses = [vname(by_id[l["b"] if l["a"] == p["id"] else l["a"]]) for l in links
                           if l["kind"] == "spouse" and p["id"] in (l["a"], l["b"])]
                for title, values in [("Father:", fathers), ("Mother:", mothers),
                                      ("Spouse(s):", spouses), ("Children:", children)]:
                    st.write(f'**{v(title)}**', ", ".join(values) or v("Not recorded"))
                if p["notes"]:
                    st.caption(v("Notes:") + " " + v(p["notes"]))

elif page == "Add Member":
    with st.form("add"):
        name = st.text_input("Full name *")
        branch = st.text_input("Family branch")
        profession = st.text_input("Profession")
        bio = st.text_area("Biography")
        status = st.selectbox("Life status", ["Unknown", "Living", "Deceased"])
        go = st.form_submit_button("Add member")
    if go:
        if not name.strip():
            st.error("Name required")
        else:
            # UUID-based IDs avoid collisions when multiple users add members simultaneously.
            next_id = "P" + uuid.uuid4().hex[:16].upper()
            try:
                sb.table("people").insert({"id": next_id, "name": name.strip(),
                    "branch": branch.strip(), "profession": profession.strip(),
                    "bio": bio.strip(), "status": status}).execute()
                mutation_success(f"Added {name} as {next_id}. Use Link Relatives to connect the member.")
            except Exception as exc:
                st.error(f"Unable to add member: {exc}")

elif page == "Link Relatives":
    st.subheader("Create a relationship")
    if len(label_list) < 2:
        st.info("Add at least two family members before linking them.")
    else:
        with st.form("link"):
            first = st.selectbox("Person A (parent if parent-child)", label_list)
            second = st.selectbox("Person B (child if parent-child)", label_list, index=1)
            kind = st.selectbox("Relationship", ["parent", "spouse", "sibling"],
                format_func=lambda x: {"parent": "Parent → Child", "spouse": "Marriage / Spouse", "sibling": "Sibling"}[x])
            role = st.selectbox("Parent type (only for Parent → Child)",
                                ["father", "mother", "unspecified"], format_func=str.title)
            go = st.form_submit_button("Create link")
        if go:
            a, b = labels[first], labels[second]
            if a == b:
                st.error("Choose two different people.")
            else:
                if kind != "parent":
                    a, b = sorted((a, b))
                edges = [(l["a"], l["b"]) for l in links if l["kind"] == "parent"]
                if kind == "parent" and follows(b, a, edges):
                    st.error("This would create an ancestry cycle. Remove the incorrect reversed link first.")
                else:
                    try:
                        sb.table("links").insert({"a": a, "b": b, "kind": kind,
                            "parent_role": role if kind == "parent" and role != "unspecified" else ""}).execute()
                        mutation_success("Relationship added.")
                    except Exception as exc:
                        st.warning(f"Duplicate or invalid link: {exc}")
    st.divider()
    st.subheader("Set Father / Mother for existing parent links")
    existing_parents = [l for l in links if l["kind"] == "parent"]
    if existing_parents:
        chosen_parent = st.selectbox("Existing parent-child link", range(len(existing_parents)),
            format_func=lambda i: relationship_label(existing_parents[i], by_id))
        selected_parent = existing_parents[chosen_parent]
        roles = ["", "father", "mother"]
        current_role = selected_parent.get("parent_role", "")
        new_role = st.selectbox("Identify parent as", roles,
            index=roles.index(current_role) if current_role in roles else 0,
            format_func=lambda x: {"": "Unspecified", "father": "Father", "mother": "Mother"}[x])
        if st.button("Save parent type"):
            try:
                sb.table("links").update({"parent_role": new_role}).eq("a", selected_parent["a"]).eq(
                    "b", selected_parent["b"]).eq("kind", "parent").execute()
                mutation_success("Parent type updated.")
            except Exception as exc:
                st.error(f"Could not update parent type: {exc}")
    else:
        st.info("No parent-child links to update.")

elif page == "Unlink Relatives":
    st.subheader("🔗 Remove an incorrect relationship")
    st.info("Removing a relationship does not delete either family member.")
    if not links:
        st.info("No relationships are recorded.")
    else:
        person_filter = st.selectbox("Filter relationships by member", ["All members"] + label_list)
        target_id = labels.get(person_filter)
        visible = [l for l in links if target_id is None or target_id in (l["a"], l["b"])]
        if not visible:
            st.warning("No relationships found for this member.")
        else:
            idx = st.selectbox("Existing relationship to remove", range(len(visible)),
                format_func=lambda i: relationship_label(visible[i], by_id))
            selected_link = visible[idx]
            st.write("**Selected:**", relationship_label(selected_link, by_id))
            confirm = st.checkbox("I confirm I want to remove only this relationship.")
            if st.button("Remove Relationship", type="primary", disabled=not confirm):
                try:
                    response = sb.table("links").delete().eq("a", selected_link["a"]).eq(
                        "b", selected_link["b"]).eq("kind", selected_link["kind"]).execute()
                    if response.data:
                        mutation_success("Relationship removed. Both family members are preserved.")
                    else:
                        st.warning("Relationship no longer exists. Refresh and try again.")
                except Exception as exc:
                    st.error(f"Could not remove relationship: {exc}")

elif page == "Edit Member / Photo":
    if not label_list:
        st.info("Add a member first.")
    else:
        chosen = st.selectbox("Person to update", label_list)
        p = by_id[labels[chosen]]
        with st.form("edit"):
            name = st.text_input("Full name", value=p["name"])
            branch = st.text_input("Branch", value=p["branch"])
            prof = st.text_input("Profession", value=p["profession"])
            bio = st.text_area("Biography", value=p["bio"])
            notes = st.text_area("Notes", value=p["notes"])
            birth = st.text_input("Birth year", value=p["birth_year"])
            statuses = ["Unknown", "Living", "Deceased"]
            status = st.selectbox("Life status", statuses,
                index=statuses.index(p["status"]) if p["status"] in statuses else 0)
            image = st.file_uploader("Photograph JPG/PNG, under 2 MB", type=["jpg", "jpeg", "png"])
            go = st.form_submit_button("Save changes")
        if go:
            if not name.strip():
                st.error("Name is required")
            elif birth.strip() and (not birth.isdigit() or not 1000 <= int(birth) <= 2200):
                st.error("Enter a valid year or leave blank")
            elif image and image.size > 2_000_000:
                st.error("Photo must be under 2 MB")
            else:
                fn = p["photo"]
                uploaded_new = False
                if image:
                    try:
                        fn = upload_photo(image, p["id"])
                        uploaded_new = True
                    except (UnidentifiedImageError, OSError, ValueError):
                        st.error("Invalid image file")
                        st.stop()
                    except Exception as exc:
                        st.error(f"Photo upload failed: {exc}")
                        st.stop()
                try:
                    sb.table("people").update({"name": name.strip(), "branch": branch.strip(),
                        "profession": prof.strip(), "bio": bio.strip(), "notes": notes.strip(),
                        "birth_year": birth.strip(), "status": status, "photo": fn}).eq("id", p["id"]).execute()
                    # Remove old photo only after successful database update.
                    if uploaded_new and p["photo"] and p["photo"] != fn:
                        try:
                            sb.storage.from_(BUCKET).remove([p["photo"]])
                        except Exception:
                            pass
                    mutation_success("Member changes saved.")
                except Exception as exc:
                    st.error(f"Could not save changes: {exc}")

elif page == "Delete Member":
    st.header("🗑️ Delete Family Member")
    st.warning("Deleting a member also removes every relationship involving that person.")
    if not label_list:
        st.info("No members to delete.")
    else:
        selected = st.selectbox("Select Member to Delete", label_list)
        person_id = labels[selected]
        st.write("Selected Member:", by_id[person_id]["name"])
        confirm = st.checkbox("Yes, I want to permanently delete this member")
        if st.button("Delete Member", disabled=not confirm):
            try:
                # SQL foreign keys use ON DELETE CASCADE so links disappear atomically.
                sb.table("people").delete().eq("id", person_id).execute()
                if by_id[person_id]["photo"]:
                    try:
                        sb.storage.from_(BUCKET).remove([by_id[person_id]["photo"]])
                    except Exception:
                        pass
                mutation_success("Member deleted successfully!")
            except Exception as exc:
                st.error(f"Could not delete member: {exc}")

elif page == "Export CSV":
    for title, rows, cols in [
        ("Members", people, ["id", "name", "branch", "notes", "profession", "bio", "birth_year", "status", "photo"]),
        ("Links", links, ["a", "b", "kind", "parent_role"]),
    ]:
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=cols, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
        st.download_button("Download " + title + " CSV", output.getvalue(),
            file_name=f"sandu_{title.lower()}.csv", mime="text/csv")
    st.warning("CSV does not include photo bytes. Back up Supabase Storage separately.")

elif page == "Pending Details":
    st.subheader("Members with missing details")
    pending = [p for p in people if not p["branch"] or not p["profession"] or
               not p["birth_year"] or not p["bio"] or p["status"] == "Unknown"]
    if not pending:
        st.success("No incomplete member profiles found.")
    else:
        for p in pending:
            missing = [label for label, value in [
                ("Branch", p["branch"]), ("Profession", p["profession"]),
                ("Birth year", p["birth_year"]), ("Biography", p["bio"]),
                ("Life status", "" if p["status"] == "Unknown" else p["status"]),
            ] if not value]
            st.warning(f'{p["name"]} [{p["id"]}]: Missing {", ".join(missing)}')
    st.caption("Parent records not explicitly supplied remain unknown. Life status defaults to Unknown.")

st.sidebar.divider()
st.sidebar.caption("Family-only application. Use individual accounts and access policies before wider publication.")
