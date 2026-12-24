import csv
import io
import json
import sqlite3
import uuid
from pathlib import Path

import streamlit as st
from PIL import Image, UnidentifiedImageError
try:
    from deep_translator import GoogleTranslator
except ImportError:
    GoogleTranslator = None

st.set_page_config(page_title='Sandu Sena Family', page_icon='🌳', layout='wide')
ROOT = Path(__file__).resolve().parent
DB = ROOT / 'sandu_sena.db'
PHOTO_DIR = ROOT / 'photos'
PHOTO_DIR.mkdir(exist_ok=True)

# New feature: a VIEW-ONLY translation selector. None of the saved data is translated.
# All data entry and administration menus remain in English as in your original app.
view_language = st.sidebar.selectbox(
    '🌐 View language / भाषा', ['English', 'हिंदी', 'मराठी'], key='view_language'
)
LANG_CODES = {'English': 'en', 'हिंदी': 'hi', 'मराठी': 'mr'}
language_code = LANG_CODES[view_language]

# Translate using the Google Translate service through deep-translator.
# Cached results avoid repeat network calls each time Streamlit reruns.
@st.cache_data(show_spinner=False, ttl=86400, max_entries=25000)
def translate_google(text, target):
    text = str(text or '')
    if not text.strip() or target == 'en' or GoogleTranslator is None:
        return text
    try:
        translator = GoogleTranslator(source='auto', target=target)
        results = []
        # Use short segments to accommodate Google Translate's per-request limits.
        # Keeping paragraphs separate also preserves biography readability.
        paragraphs = text.split('\n')
        for paragraph in paragraphs:
            if not paragraph.strip():
                results.append(paragraph)
                continue
            transformed = []
            remaining = paragraph
            while remaining:
                if len(remaining) <= 3000:
                    chunk, remaining = remaining, ''
                else:
                    split_at = remaining.rfind(' ', 0, 3000)
                    if split_at < 500:
                        split_at = 3000
                    chunk, remaining = remaining[:split_at], remaining[split_at:].lstrip()
                transformed.append(translator.translate(chunk) or chunk)
            results.append(' '.join(transformed))
        return '\n'.join(results)
    except Exception:
        # A temporary network or translation service failure never deletes data.
        return text


def v(text):
    """Translate *displayed* information. Database values are always English/original."""
    return translate_google(text, language_code)


def vname(person):
    return v(person['name'])


def dot_escape(text):
    return str(text).replace('\\', '\\\\').replace('"', '\\"').replace('\n', ' ')


def connect():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    return conn


def setup():
    with connect() as conn:
        conn.executescript('''
        CREATE TABLE IF NOT EXISTS people (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            branch TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            profession TEXT NOT NULL DEFAULT '',
            bio TEXT NOT NULL DEFAULT '',
            birth_year TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'Unknown',
            photo TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS links (
            a TEXT NOT NULL REFERENCES people(id),
            b TEXT NOT NULL REFERENCES people(id),
            kind TEXT NOT NULL CHECK(kind IN ('parent','spouse','sibling')),
            PRIMARY KEY(a,b,kind),
            CHECK(a<>b)
        );
        ''')
        # Original migration retained. Existing relationships are not removed.
        columns = {row[1] for row in conn.execute('PRAGMA table_info(links)')}
        if 'parent_role' not in columns:
            conn.execute("ALTER TABLE links ADD COLUMN parent_role TEXT NOT NULL DEFAULT ''")
        if conn.execute('SELECT COUNT(*) FROM people').fetchone()[0] == 0:
            seed_file = ROOT / 'seed_family.json'
            if seed_file.exists():
                seed = json.loads(seed_file.read_text(encoding='utf-8'))
                for person in seed.get('people', []):
                    cols = ['id', 'name', 'branch', 'notes', 'profession', 'bio',
                            'birth_year', 'status', 'photo']
                    conn.execute('INSERT INTO people VALUES (?,?,?,?,?,?,?,?,?)',
                                 tuple(person.get(col, '') for col in cols))
                for kind, key in [('parent', 'parents'), ('spouse', 'spouses'),
                                   ('sibling', 'siblings')]:
                    for a, b in seed.get(key, []):
                        conn.execute('INSERT OR IGNORE INTO links(a,b,kind) VALUES (?,?,?)',
                                     (a, b, kind))


def all_data():
    with connect() as conn:
        people = [dict(row) for row in conn.execute('SELECT * FROM people ORDER BY id')]
        links = [dict(row) for row in conn.execute('SELECT * FROM links ORDER BY kind,a,b')]
    return people, links


def follows(start, target, edges):
    todo = [start]
    seen = set()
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
    nodes = {p['id'] for p in people}
    if focused:
        nodes = {focused}
        for link in links:
            if focused in (link['a'], link['b']):
                nodes.update((link['a'], link['b']))
    lines = [
        'digraph G {', 'rankdir=TB;',
        'graph [bgcolor="transparent", nodesep=0.45, ranksep=0.7];',
        'node [shape=box,style="rounded,filled",fontname="Arial",fillcolor="#e6f3f2",color="#167a7f"];',
        'edge [color="#64748b",fontname="Arial"];'
    ]
    for p in people:
        if p['id'] not in nodes:
            continue
        # Only on-screen graph labels are translated. IDs and DB rows unchanged.
        label = dot_escape(vname(p))
        color = '#fff0e4' if p['status'] == 'Deceased' else '#e6f3f2'
        lines.append(f'"{dot_escape(p["id"])}" [label="{label}", fillcolor="{color}"];')
    for link in links:
        a, b, kind = link['a'], link['b'], link['kind']
        if a in nodes and b in nodes:
            if kind == 'parent':
                lines.append(f'"{dot_escape(a)}" -> "{dot_escape(b)}" [label="{dot_escape(v("parent"))}"];')
            else:
                lines.append(f'"{dot_escape(a)}" -> "{dot_escape(b)}" [style=dashed,dir=none,constraint=false,label="{dot_escape(v(kind))}"];')
    return '\n'.join(lines + ['}'])


def relationship_label(link, by_id):
    a = by_id[link['a']]['name']
    b = by_id[link['b']]['name']
    if link['kind'] == 'parent':
        role = link.get('parent_role') or 'Unspecified parent'
        return f'{a} [{link["a"]}] → {b} [{link["b"]}] ({role.title()} → Child)'
    return f'{a} [{link["a"]}] ↔ {b} [{link["b"]}] ({link["kind"].title()})'


setup()
people, links = all_data()
by_id = {p['id']: p for p in people}
labels = {f'{p["name"]} [{p["id"]}]': p['id'] for p in people}
label_list = list(labels)

st.title('🌳 Sandu Sena | Family Heritage')
st.caption('User-provided family structure • Unverified details marked pending • Use locally for testing')
page = st.sidebar.radio('Menu', [
    'Family Tree', 'Find a Person', 'Add Member', 'Link Relatives',
    'Unlink Relatives', 'Edit Member / Photo', 'Delete Member',
    'Export CSV', 'Pending Details'
])

# HOME / SEARCH ONLY: translations do not change the underlying app forms.
if page == 'Family Tree':
    col1, col2, col3 = st.columns(3)
    col1.metric(v('Members'), len(people))
    col2.metric(v('Parent-child links'), sum(x['kind'] == 'parent' for x in links))
    col3.metric(v('Marriages'), sum(x['kind'] == 'spouse' for x in links))
    selected = st.selectbox(
        v('View family'), ['Entire family'] + label_list,
        format_func=lambda s: v('Entire family') if s == 'Entire family'
        else f'{vname(by_id[labels[s]])} [{labels[s]}]'
    )
    st.graphviz_chart(graph(people, links, labels[selected] if selected != 'Entire family' else None),
                      use_container_width=True)
    st.markdown('**' + v('Legend:') + '** ' + v('Solid arrow = parent → child; dashed = marriage or sibling relationship.'))
    st.info(v('Missing wife names and unspecified maternal links have not been invented.'))

elif page == 'Find a Person':
    # Search remains in English for data entry, but it can also match translated names.
    q = st.text_input(v('Search name, profession, or family branch'))
    matches = [p for p in people if q.casefold() in
               (p['name'] + ' ' + p['profession'] + ' ' + p['branch']).casefold()
               or (q and language_code != 'en' and q.casefold() in vname(p).casefold())]
    st.write(f'{len(matches)} {v("matches")}')
    for p in matches:
        with st.expander(f'{vname(p)} ({p["id"]})', expanded=len(matches) == 1):
            col1, col2 = st.columns([1, 3])
            with col1:
                path = PHOTO_DIR / p['photo'] if p['photo'] else None
                if path and path.is_file():
                    st.image(str(path), width=170)
                else:
                    st.text(v('No photograph'))
            with col2:
                st.write(f'**{v("Branch:")}**', v(p['branch']) if p['branch'] else v('Unknown'))
                st.write(f'**{v("Profession:")}**', v(p['profession']) if p['profession'] else v('Not recorded'))
                st.write(f'**{v("Biography:")}**', v(p['bio']) if p['bio'] else v('Not recorded'))
                st.write(f'**{v("Birth year:")}**', p['birth_year'] or v('Unknown'))
                st.write(f'**{v("Life status:")}**', v(p['status']))
                if p['status'] == 'Deceased':
                    st.info('🤲 ' + v('May Allah grant them Jannat. Ameen.'))
                parent_links = [l for l in links
                                if l['kind'] == 'parent' and l['b'] == p['id']]
                fathers = [vname(by_id[l['a']]) for l in parent_links if l['parent_role'] == 'father']
                mothers = [vname(by_id[l['a']]) for l in parent_links if l['parent_role'] == 'mother']
                unspecified = [vname(by_id[l['a']]) for l in parent_links
                               if l['parent_role'] not in ('father', 'mother')]
                children = [vname(by_id[l['b']]) for l in links
                            if l['kind'] == 'parent' and l['a'] == p['id']]
                spouses = [vname(by_id[l['b'] if l['a'] == p['id'] else l['a']])
                           for l in links if l['kind'] == 'spouse'
                           and p['id'] in (l['a'], l['b'])]
                st.write(f'**{v("Father:")}**', ', '.join(fathers) or v('Not recorded'))
                st.write(f'**{v("Mother:")}**', ', '.join(mothers) or v('Not recorded'))
                # As in the original app, unspecified parents remain hidden here.
                st.write(f'**{v("Spouse(s):")}**', ', '.join(spouses) or v('Not recorded'))
                st.write(f'**{v("Children:")}**', ', '.join(children) or v('Not recorded'))
                if p['notes']:
                    st.caption(v('Notes:') + ' ' + v(p['notes']))

elif page == 'Add Member':
    with st.form('add'):
        name = st.text_input('Full name *')
        branch = st.text_input('Family branch')
        profession = st.text_input('Profession')
        bio = st.text_area('Biography')
        status = st.selectbox('Life status', ['Unknown', 'Living', 'Deceased'])
        go = st.form_submit_button('Add member')
    if go:
        if not name.strip():
            st.error('Name required')
        else:
            numeric_ids = [int(p['id'][1:]) for p in people
                           if p['id'].startswith('P') and p['id'][1:].isdigit()]
            next_id = f'P{max(numeric_ids, default=0) + 1:03d}'
            with connect() as conn:
                conn.execute('INSERT INTO people(id,name,branch,profession,bio,status) VALUES(?,?,?,?,?,?)',
                             (next_id, name.strip(), branch.strip(), profession.strip(),
                              bio.strip(), status))
            st.success(f'Added {name} as {next_id}. Use Link Relatives to connect the member.')
            st.rerun()

elif page == 'Link Relatives':
    st.subheader('Create a relationship')
    if len(label_list) < 2:
        st.info('Add at least two family members before linking them.')
    else:
        with st.form('link'):
            first = st.selectbox('Person A (parent if parent-child)', label_list)
            second = st.selectbox('Person B (child if parent-child)', label_list, index=1)
            kind = st.selectbox('Relationship', ['parent', 'spouse', 'sibling'],
                                format_func=lambda x: {
                                    'parent': 'Parent → Child',
                                    'spouse': 'Marriage / Spouse',
                                    'sibling': 'Sibling'
                                }[x])
            role = st.selectbox('Parent type (only for Parent → Child)',
                                ['father', 'mother', 'unspecified'], format_func=str.title)
            go = st.form_submit_button('Create link')
        if go:
            a, b = labels[first], labels[second]
            if a == b:
                st.error('Choose two different people.')
            else:
                if kind != 'parent':
                    a, b = sorted((a, b))
                edges = [(l['a'], l['b']) for l in links if l['kind'] == 'parent']
                if kind == 'parent' and follows(b, a, edges):
                    st.error('This would create an ancestry cycle. Remove any incorrect reversed link on Unlink Relatives first.')
                else:
                    try:
                        with connect() as conn:
                            conn.execute(
                                'INSERT INTO links(a,b,kind,parent_role) VALUES(?,?,?,?)',
                                (a, b, kind, role if kind == 'parent' and role != 'unspecified' else '')
                            )
                        st.success('Relationship added.')
                        st.rerun()
                    except sqlite3.IntegrityError:
                        st.warning('Duplicate or invalid link.')

    st.divider()
    st.subheader('Set Father / Mother for existing parent links')
    st.caption('Older parent links have no recorded role. Assign a role without removing or recreating them.')
    existing_parents = [l for l in links if l['kind'] == 'parent']
    if existing_parents:
        chosen_parent = st.selectbox(
            'Existing parent-child link', range(len(existing_parents)),
            format_func=lambda idx: relationship_label(existing_parents[idx], by_id),
            key='existing_parent_role'
        )
        selected_parent = existing_parents[chosen_parent]
        roles = ['', 'father', 'mother']
        new_role = st.selectbox('Identify parent as', roles,
                                index=roles.index(selected_parent.get('parent_role', ''))
                                if selected_parent.get('parent_role', '') in roles else 0,
                                format_func=lambda x: {'': 'Unspecified', 'father': 'Father', 'mother': 'Mother'}[x])
        if st.button('Save parent type'):
            with connect() as conn:
                conn.execute('UPDATE links SET parent_role=? WHERE a=? AND b=? AND kind=?',
                             (new_role, selected_parent['a'], selected_parent['b'], 'parent'))
            st.success('Parent type updated.')
            st.rerun()
    else:
        st.info('No parent-child links to update.')

elif page == 'Unlink Relatives':
    st.subheader('🔗 Remove an incorrect relationship')
    st.info('Removing a relationship does not delete either family member.')
    if not links:
        st.info('No relationships are recorded.')
    else:
        person_filter = st.selectbox('Filter relationships by member', ['All members'] + label_list)
        target_id = labels.get(person_filter)
        visible = [l for l in links if target_id is None or target_id in (l['a'], l['b'])]
        if not visible:
            st.warning('No relationships found for this member.')
        else:
            selected_idx = st.selectbox('Existing relationship to remove', range(len(visible)),
                                        format_func=lambda idx: relationship_label(visible[idx], by_id))
            selected_link = visible[selected_idx]
            st.write('**Selected:**', relationship_label(selected_link, by_id))
            confirm = st.checkbox('I confirm I want to remove only this relationship.')
            if st.button('Remove Relationship', type='primary', disabled=not confirm):
                with connect() as conn:
                    cursor = conn.execute('DELETE FROM links WHERE a=? AND b=? AND kind=?',
                                          (selected_link['a'], selected_link['b'], selected_link['kind']))
                if cursor.rowcount == 1:
                    st.success('Relationship removed. Both family members are preserved.')
                    st.rerun()
                else:
                    st.warning('Relationship no longer exists. Refresh and try again.')

elif page == 'Edit Member / Photo':
    if not label_list:
        st.info('Add a member first.')
    else:
        chosen = st.selectbox('Person to update', label_list)
        p = by_id[labels[chosen]]
        with st.form('edit'):
            name = st.text_input('Full name', value=p['name'])
            branch = st.text_input('Branch', value=p['branch'])
            prof = st.text_input('Profession', value=p['profession'])
            bio = st.text_area('Biography', value=p['bio'])
            notes = st.text_area('Notes', value=p['notes'])
            birth = st.text_input('Birth year', value=p['birth_year'])
            statuses = ['Unknown', 'Living', 'Deceased']
            status = st.selectbox('Life status', statuses,
                                  index=statuses.index(p['status']) if p['status'] in statuses else 0)
            image = st.file_uploader('Photograph JPG/PNG, under 2 MB', type=['jpg', 'jpeg', 'png'])
            go = st.form_submit_button('Save changes')
        if go:
            if not name.strip():
                st.error('Name is required')
            elif birth.strip() and (not birth.isdigit() or not 1000 <= int(birth) <= 2200):
                st.error('Enter a valid year or leave blank')
            elif image and image.size > 2_000_000:
                st.error('Photo must be under 2 MB')
            else:
                fn = p['photo']
                if image:
                    try:
                        raw = image.getvalue()
                        preview = Image.open(io.BytesIO(raw))
                        preview.verify()
                        converted = Image.open(io.BytesIO(raw)).convert('RGB')
                        converted.thumbnail((1200, 1200))
                        fn = p['id'] + '_' + uuid.uuid4().hex[:8] + '.jpg'
                        converted.save(PHOTO_DIR / fn, 'JPEG')
                    except (UnidentifiedImageError, OSError, ValueError):
                        st.error('Invalid image file')
                        st.stop()
                with connect() as conn:
                    conn.execute('''UPDATE people SET name=?,branch=?,profession=?,bio=?,
                                    notes=?,birth_year=?,status=?,photo=? WHERE id=?''',
                                 (name.strip(), branch.strip(), prof.strip(), bio.strip(),
                                  notes.strip(), birth.strip(), status, fn, p['id']))
                st.success('Saved')
                st.rerun()

elif page == 'Delete Member':
    st.header('🗑️ Delete Family Member')
    st.warning('Deleting a member also removes every relationship involving that person. Use Unlink Relatives to correct a relationship instead.')
    if not label_list:
        st.info('No members to delete.')
    else:
        selected = st.selectbox('Select Member to Delete', label_list)
        person_id = labels[selected]
        st.write('Selected Member:', by_id[person_id]['name'])
        confirm = st.checkbox('Yes, I want to permanently delete this member')
        if st.button('Delete Member', disabled=not confirm):
            with connect() as conn:
                conn.execute('DELETE FROM links WHERE a=? OR b=?', (person_id, person_id))
                conn.execute('DELETE FROM people WHERE id=?', (person_id,))
            st.success('Member deleted successfully!')
            st.rerun()

elif page == 'Export CSV':
    for title, rows, cols in [
        ('Members', people, ['id', 'name', 'branch', 'notes', 'profession', 'bio',
                             'birth_year', 'status', 'photo']),
        ('Links', links, ['a', 'b', 'kind', 'parent_role'])
    ]:
        f = io.StringIO()
        writer = csv.DictWriter(f, fieldnames=cols)
        writer.writeheader()
        writer.writerows(rows)
        st.download_button('Download ' + title + ' CSV', f.getvalue(),
                           file_name=f'sandu_{title.lower()}.csv', mime='text/csv')
    st.warning('Back up sandu_sena.db and photos/ separately. CSV does not contain images.')

elif page == 'Pending Details':
    seed_file = ROOT / 'seed_family.json'
    if seed_file.exists():
        data = json.loads(seed_file.read_text(encoding='utf-8'))
        for item in data.get('pending', []):
            st.warning(item.get('note', 'Pending confirmation'))
    st.markdown('- Unnamed spouses of Rustom, Sandu, Budhan, Abdul and Usman can be added later.\n'
                '- Parent records not explicitly supplied remain unknown.\n'
                '- Life status defaults to Unknown, never assumed deceased.')

st.sidebar.divider()
st.sidebar.caption('Local prototype only. No login or consent management. Do not publish privately identifying family data.')
