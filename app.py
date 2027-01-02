import csv
import hmac
import io
import logging
import uuid

import streamlit as st
from PIL import Image, UnidentifiedImageError
from supabase import create_client
from sandu_ai import show_sandu_chatbot

# The interactive component is optional. Its failure must not stop the app.
try:
    from streamlit_agraph import agraph, Node, Edge, Config
    AGRAPH_AVAILABLE = True
except Exception:
    AGRAPH_AVAILABLE = False

st.set_page_config(page_title='Sandu Sena Family', page_icon='🌳', layout='wide')
st.markdown('''<style>
.st-key-sandu_ai_button button {background:#111827!important;color:#fff!important;border:2px solid #10b981!important;border-radius:14px!important;font-size:18px!important;font-weight:900!important;min-height:54px!important;box-shadow:0 4px 12px #0003!important}
.st-key-sandu_ai_button button p {color:#fff!important;font-weight:900!important;font-size:18px!important}
.st-key-sandu_ai_button button:hover {background:#064e3b!important;color:#fff!important}
</style>''', unsafe_allow_html=True)

for secret in ('SUPABASE_URL', 'SUPABASE_KEY', 'ADMIN_PASSWORD', 'OWNER_PASSWORD'):
    if not st.secrets.get(secret):
        st.error(f'Missing secret: {secret}')
        st.stop()

if not st.session_state.get('authenticated', False):
    st.title('🌳 Sandu Sena | Family Heritage')
    st.caption('💻 Developed & Designed by Rafiq Shaikh')
    with st.form('login'):
        password = st.text_input('Family access password', type='password')
        submitted = st.form_submit_button('Sign in')
    if submitted:
        if hmac.compare_digest(password, str(st.secrets['ADMIN_PASSWORD'])):
            st.session_state.update(authenticated=True, is_admin=False)
            st.rerun()
        st.error('Incorrect password')
    st.stop()

if st.sidebar.button('Sign out'):
    st.session_state.update(authenticated=False, is_admin=False)
    for key in ('sandu_chat_history', 'tree_person_id', 'owner_password'):
        st.session_state.pop(key, None)
    st.rerun()

if not st.session_state.get('is_admin', False):
    with st.sidebar.expander('🔐 Owner Access'):
        with st.form('owner_login', clear_on_submit=True):
            owner_password = st.text_input('Owner password', type='password')
            unlock = st.form_submit_button('Unlock Admin')
        if unlock:
            if hmac.compare_digest(owner_password, str(st.secrets['OWNER_PASSWORD'])):
                st.session_state['is_admin'] = True
                st.rerun()
            st.error('Incorrect owner password')
else:
    st.sidebar.success('👑 Administrator: Rafiq Shaikh')
    if st.sidebar.button('Switch to View Mode'):
        st.session_state['is_admin'] = False
        st.rerun()


def require_admin():
    if not st.session_state.get('authenticated') or not st.session_state.get('is_admin'):
        st.error('Administrator access required')
        st.stop()


@st.cache_resource(show_spinner=False)
def get_supabase_client():
    return create_client(st.secrets['SUPABASE_URL'], st.secrets['SUPABASE_KEY'])


sb = get_supabase_client()
BUCKET = 'family-photos'
language = st.sidebar.selectbox('🌐 View language / भाषा', ['English', 'हिंदी', 'मराठी'])
LANG = {'English': 'en', 'हिंदी': 'hi', 'मराठी': 'mr'}[language]
UI = {
    'Family Tree': ('वंश वृक्ष', 'वंशवृक्ष'), 'Find a Person': ('व्यक्ति खोजें', 'व्यक्ती शोधा'),
    'Add Member': ('सदस्य जोड़ें', 'सदस्य जोडा'), 'Link Relatives': ('रिश्ते जोड़ें', 'नाती जोडा'),
    'Unlink Relatives': ('रिश्ते हटाएँ', 'नाती काढा'),
    'Edit Member / Photo': ('सदस्य / फोटो संपादित करें', 'सदस्य / फोटो संपादित करा'),
    'Delete Member': ('सदस्य हटाएँ', 'सदस्य हटवा'), 'Export CSV': ('CSV डाउनलोड करें', 'CSV डाउनलोड करा'),
    'Pending Details': ('अधूरी जानकारी', 'अपूर्ण माहिती'), 'Menu': ('मेनू', 'मेनू'),
    'Members': ('सदस्य', 'सदस्य'),
    'Parent-child links': ('माता-पिता और बच्चे के रिश्ते', 'पालक-मूल संबंध'),
    'Marriages': ('विवाह', 'विवाह'), 'View family': ('परिवार देखें', 'कुटुंब पाहा'),
    'Entire family': ('पूरा परिवार', 'संपूर्ण कुटुंब'),
    'Branch:': ('शाखा:', 'शाखा:'), 'Profession:': ('पेशा:', 'व्यवसाय:'),
    'Birth year:': ('जन्म वर्ष:', 'जन्म वर्ष:'), 'Life status:': ('जीवन स्थिति:', 'जीवन स्थिती:'),
    'Father:': ('पिता:', 'वडील:'), 'Mother:': ('माता:', 'आई:'),
    'Spouse(s):': ('जीवनसाथी:', 'जोडीदार:'), 'Children:': ('बच्चे:', 'मुले:'),
    'Notes:': ('टिप्पणियाँ:', 'नोंदी:'), 'Not recorded': ('दर्ज नहीं', 'नोंद नाही'),
    'Unknown': ('अज्ञात', 'अज्ञात'), 'Living': ('जीवित', 'हयात'),
    'Deceased': ('दिवंगत', 'दिवंगत'), 'father': ('पिता', 'वडील'),
    'mother': ('माता', 'आई'), 'unspecified': ('अनिर्दिष्ट', 'नमूद नाही'),
    'Parent → Child': ('माता-पिता → बच्चा', 'पालक → मूल'),
    'Marriage / Spouse': ('विवाह / जीवनसाथी', 'विवाह / जोडीदार'),
    'Sibling': ('भाई-बहन', 'भावंड'),
}


def v(text):
    text = str(text or '')
    return text if LANG == 'en' or text not in UI else UI[text][0 if LANG == 'hi' else 1]


def biography_text(p):
    return next((str(p[k]).strip() for k in ('bio_hi', 'bio', 'bio_mr')
                 if p.get(k) and str(p[k]).strip()), '')


def fetch_all(table, ordering):
    rows, offset = [], 0
    while True:
        query = sb.table(table).select('*')
        for col in ordering:
            query = query.order(col)
        batch = query.range(offset, offset + 499).execute().data or []
        rows.extend(batch)
        if len(batch) < 500:
            return rows
        offset += 500


@st.cache_data(ttl=300, max_entries=5, show_spinner=False)
def load_family_data():
    return fetch_all('people', ['id']), fetch_all('links', ['kind', 'a', 'b'])


@st.cache_data(ttl=3600, max_entries=100, show_spinner=False)
def get_photo(filename):
    return sb.storage.from_(BUCKET).download(filename)


def show_photo(filename):
    if not filename:
        st.caption('No photograph')
        return
    try:
        st.image(get_photo(filename), width=170)
    except Exception:
        st.caption('Photograph unavailable')


def upload_photo(image, pid):
    require_admin()
    raw = image.getvalue()
    Image.open(io.BytesIO(raw)).verify()
    converted = Image.open(io.BytesIO(raw)).convert('RGB')
    converted.thumbnail((1200, 1200))
    out = io.BytesIO()
    converted.save(out, 'JPEG', quality=85)
    filename = f'{pid}_{uuid.uuid4().hex[:12]}.jpg'
    sb.storage.from_(BUCKET).upload(path=filename, file=out.getvalue(),
        file_options={'content-type': 'image/jpeg', 'upsert': 'false'})
    return filename


def done(message):
    load_family_data.clear()
    st.session_state['notice'] = message
    st.rerun()


def canonical_link(a, b, kind, parent_role=''):
    if kind in ('spouse', 'sibling'):
        a, b = sorted((a, b))
    return {'a': a, 'b': b, 'kind': kind,
            'parent_role': parent_role if kind == 'parent' else ''}


def link_exists(a, b, kind, existing):
    return any(l.get('kind') == kind and (
        (l.get('a') == a and l.get('b') == b) or
        (kind in ('spouse', 'sibling') and l.get('a') == b and l.get('b') == a)
    ) for l in existing)


def insert_link_if_missing(link, existing):
    if link_exists(link['a'], link['b'], link['kind'], existing):
        return False
    sb.table('links').insert(link).execute()
    existing.append(link)
    return True


def follows(start, target, edges):
    todo, seen, adjacency = [start], set(), {}
    for a, b in edges:
        adjacency.setdefault(a, []).append(b)
    while todo:
        x = todo.pop()
        if x == target:
            return True
        if x not in seen:
            seen.add(x)
            todo.extend(adjacency.get(x, []))
    return False


def link_label(l, by_id):
    return f'{by_id[l["a"]]["name"]} [{l["a"]}] → {by_id[l["b"]]["name"]} [{l["b"]}] ({l.get("parent_role") or l["kind"]})'


def show_person_profile(p, links, by_id, back_button=True):
    st.subheader('📖 ' + p['name'])
    if back_button and st.button('⬅ Back to Family Tree'):
        st.session_state.pop('tree_person_id', None)
        st.rerun()
    a, b = st.columns([1, 3])
    with a:
        show_photo(p.get('photo'))
    with b:
        st.write('**' + v('Branch:') + '**', p.get('branch') or v('Not recorded'))
        st.write('**' + v('Profession:') + '**', p.get('profession') or v('Not recorded'))
        st.write('**📖 जीवन परिचय:**')
        bio = biography_text(p)
        if bio:
            st.write(bio)
        else:
            st.info('जीवन परिचय उपलब्ध नहीं है।')
        st.write('**' + v('Birth year:') + '**', p.get('birth_year') or v('Unknown'))
        st.write('**' + v('Life status:') + '**', v(p.get('status')))
        if p.get('status') == 'Deceased':
            st.info('🤲 May Allah grant them Jannat. Ameen.')
        parents = [l for l in links if l['kind'] == 'parent' and l['b'] == p['id']]
        fathers = [by_id[l['a']]['name'] for l in parents if l.get('parent_role') == 'father' and l['a'] in by_id]
        mothers = [by_id[l['a']]['name'] for l in parents if l.get('parent_role') == 'mother' and l['a'] in by_id]
        children = [by_id[l['b']]['name'] for l in links if l['kind'] == 'parent' and l['a'] == p['id'] and l['b'] in by_id]
        spouses = [by_id[l['b'] if l['a'] == p['id'] else l['a']]['name'] for l in links
                   if l['kind'] == 'spouse' and p['id'] in (l['a'], l['b'])
                   and (l['b'] if l['a'] == p['id'] else l['a']) in by_id]
        for title, names in [('Father:', fathers), ('Mother:', mothers), ('Spouse(s):', spouses), ('Children:', children)]:
            st.write('**' + v(title) + '**', ', '.join(names) or v('Not recorded'))
        if p.get('notes'):
            st.caption(v('Notes:') + ' ' + str(p['notes']))


def visible_ids(people, links, focus=None):
    ids = {p['id'] for p in people}
    if focus:
        ids = {focus}
        for link in links:
            if focus in (link['a'], link['b']):
                ids.update((link['a'], link['b']))
    return ids


def interactive_tree(people, links, focus=None):
    ids = visible_ids(people, links, focus)
    nodes = [
        Node(id=p['id'], label=p['name'], shape='box', size=28,
             color='#fff0e4' if p.get('status') == 'Deceased' else '#e6f3f2',
             title='Click once to view biography', link=None)
        for p in people if p['id'] in ids
    ]
    edges = [
        Edge(source=l['a'], target=l['b'], label=l['kind'],
             dashes=l['kind'] != 'parent',
             arrows='to' if l['kind'] == 'parent' else '')
        for l in links if l['a'] in ids and l['b'] in ids
    ]
    config = Config(width=1200, height=720, directed=True, physics=False,
                    hierarchical=True, direction='UD', nodeSpacing=180,
                    levelSeparation=170, treeSpacing=220)
    return agraph(nodes=nodes, edges=edges, config=config)


def dot_escape(value):
    return str(value).replace('\\', '\\\\').replace('"', '\\"').replace('\n', ' ')


def fallback_tree(people, links, focus=None):
    ids = visible_ids(people, links, focus)
    dot = ['digraph G {', 'rankdir=TB;',
           'graph [bgcolor="transparent",nodesep=0.45,ranksep=0.7];',
           'node [shape=box,style="rounded,filled",fontname="Arial",fillcolor="#e6f3f2",color="#167a7f"];',
           'edge [color="#64748b",fontname="Arial"];']
    for p in people:
        if p['id'] in ids:
            color = '#fff0e4' if p.get('status') == 'Deceased' else '#e6f3f2'
            dot.append(f'"{dot_escape(p["id"])}" [label="{dot_escape(p["name"])}",fillcolor="{color}"];')
    for l in links:
        if l['a'] in ids and l['b'] in ids:
            a, b = dot_escape(l['a']), dot_escape(l['b'])
            if l['kind'] == 'parent':
                dot.append(f'"{a}" -> "{b}" [label="parent"];')
            else:
                dot.append(f'"{a}" -> "{b}" [style=dashed,dir=none,constraint=false,label="{dot_escape(l["kind"])}"];')
    st.graphviz_chart('\n'.join(dot + ['}']), use_container_width=True)


try:
    people, links = load_family_data()
except Exception as exc:
    st.error('Could not load Supabase records. Check tables, permissions and secrets.')
    st.exception(exc)
    st.stop()
by_id = {p['id']: p for p in people}
labels = {f'{p["name"]} [{p["id"]}]': p['id'] for p in people}
label_list = list(labels)

left, right = st.columns([3, 1], vertical_alignment='top')
with left:
    st.title('🌳 Sandu Sena | Family Heritage')
    st.caption('💻 Developed & Designed by Rafiq Shaikh')
with right:
    with st.popover('🤖 AI परिवार', use_container_width=True, key='sandu_ai_button'):
        show_sandu_chatbot(people, links, compact=True)

if 'notice' in st.session_state:
    st.success(st.session_state.pop('notice'))
viewer_menu = ['Family Tree', 'Find a Person']
admin_menu = viewer_menu + ['Add Member', 'Link Relatives', 'Unlink Relatives',
                            'Edit Member / Photo', 'Delete Member', 'Export CSV', 'Pending Details']
page = st.sidebar.radio(v('Menu'), admin_menu if st.session_state.get('is_admin') else viewer_menu, format_func=v)
if page not in viewer_menu:
    require_admin()
if st.session_state.get('is_admin') and st.sidebar.button('🔄 Refresh Family Data'):
    load_family_data.clear()
    st.rerun()

if page == 'Family Tree':
    if st.session_state.get('tree_person_id') in by_id:
        show_person_profile(by_id[st.session_state['tree_person_id']], links, by_id)
    else:
        a, b, c = st.columns(3)
        a.metric(v('Members'), len(people))
        b.metric(v('Parent-child links'), sum(l['kind'] == 'parent' for l in links))
        c.metric(v('Marriages'), sum(l['kind'] == 'spouse' for l in links))
        selected = st.selectbox(v('View family'), ['Entire family'] + label_list,
                                index=0, format_func=lambda s: v(s) if s == 'Entire family' else s)
        if people:
            focus = labels[selected] if selected != 'Entire family' else None
            if AGRAPH_AVAILABLE:
                st.caption('👆 Single-click a name in the tree to open its biography.')
                clicked = interactive_tree(people, links, focus)
                if isinstance(clicked, str) and clicked in by_id:
                    st.session_state['tree_person_id'] = clicked
                    st.rerun()
            else:
                st.warning('Interactive tree is unavailable. Use the biography selector below.')
                fallback_tree(people, links, focus)
                choices = [p for p in people if p['id'] in visible_ids(people, links, focus)]
                if choices:
                    selected_person = st.selectbox('📖 Select family member', choices,
                                                   format_func=lambda p: f'{p["name"]} [{p["id"]}]')
                    if st.button('Open Biography'):
                        st.session_state['tree_person_id'] = selected_person['id']
                        st.rerun()
        else:
            st.info('No members yet. Use Add Member to start the family tree.')
        st.caption('Solid arrow = parent → child; dashed = spouse or sibling.')

elif page == 'Find a Person':
    q = st.text_input('Search name, profession, or family branch').strip().casefold()
    if not q:
        st.info('🔎 Enter a name to search family members.')
    else:
        matches = [p for p in people if q in ' '.join(str(p.get(k) or '')
                   for k in ('name', 'profession', 'branch')).casefold()]
        st.write(len(matches), 'matches')
        if matches:
            choices = {f'{p["name"]} [{p["id"]}]': p for p in matches}
            show_person_profile(choices[st.selectbox('Select family member', list(choices))], links, by_id, False)

elif page == 'Add Member':
    st.subheader('➕ Add a family member')
    none = 'Not selected'
    options = [none] + label_list
    with st.form('add'):
        name = st.text_input('Full name *')
        branch = st.text_input('Family branch')
        profession = st.text_input('Profession')
        bio_hi = st.text_area('📖 जीवन परिचय (हिंदी)')
        status = st.selectbox('Life status', ['Unknown', 'Living', 'Deceased'], format_func=v)
        st.markdown('#### 🌳 Family relationships (optional)')
        a, b = st.columns(2)
        with a:
            father = st.selectbox('👨 Father', options)
            mother = st.selectbox('👩 Mother', options)
            spouse = st.selectbox('💍 Spouse', options)
        with b:
            child = st.selectbox('👶 Existing child (new member is parent)', options)
            role = st.selectbox('Parent role for existing child', ['unspecified', 'father', 'mother'], format_func=v)
            siblings = st.multiselect('🤝 Existing siblings', label_list)
        submit = st.form_submit_button('Add member')
    if submit:
        require_admin()
        chosen = [x for x in (father, mother, spouse, child) if x != none]
        if not name.strip():
            st.error('Name required')
        elif len(set(chosen)) != len(chosen) or set(chosen).intersection(siblings):
            st.error('Choose different people for each relationship.')
        else:
            pid = 'P' + uuid.uuid4().hex[:16].upper()
            planned = []
            if father != none:
                planned.append(canonical_link(labels[father], pid, 'parent', 'father'))
            if mother != none:
                planned.append(canonical_link(labels[mother], pid, 'parent', 'mother'))
            if spouse != none:
                planned.append(canonical_link(pid, labels[spouse], 'spouse'))
            if child != none:
                planned.append(canonical_link(pid, labels[child], 'parent', '' if role == 'unspecified' else role))
            for sibling in siblings:
                planned.append(canonical_link(pid, labels[sibling], 'sibling'))
            try:
                current = fetch_all('links', ['kind', 'a', 'b'])
                edges = [(l['a'], l['b']) for l in current if l['kind'] == 'parent']
                for link in planned:
                    if link['kind'] == 'parent' and follows(link['b'], link['a'], edges):
                        raise ValueError('Relationship would create an ancestry cycle')
                    if link['kind'] == 'parent':
                        edges.append((link['a'], link['b']))
                sb.table('people').insert({'id': pid, 'name': name.strip(), 'branch': branch.strip(),
                    'profession': profession.strip(), 'bio_hi': bio_hi.strip(), 'status': status}).execute()
            except Exception as exc:
                st.error(f'Unable to add member: {exc}')
            else:
                added, failed = 0, []
                for link in planned:
                    try:
                        added += int(insert_link_if_missing(link, current))
                    except Exception:
                        logging.exception('Link failed for %s', pid)
                        failed.append(link['kind'])
                if failed:
                    load_family_data.clear()
                    st.error(f'Member created, but these links failed: {", ".join(failed)}. Use Link Relatives.')
                else:
                    done(f'Added {name} [{pid}] with {added} link(s).')

elif page == 'Link Relatives':
    st.subheader('Create a relationship')
    if len(label_list) < 2:
        st.info('Add at least two members first.')
    else:
        with st.form('link'):
            first = st.selectbox('Person A (parent if parent-child)', label_list)
            second = st.selectbox('Person B (child if parent-child)', label_list, index=1)
            kind = st.selectbox('Relationship', ['parent', 'spouse', 'sibling'],
                format_func=lambda x: v({'parent': 'Parent → Child', 'spouse': 'Marriage / Spouse', 'sibling': 'Sibling'}[x]))
            role = st.selectbox('Parent type', ['father', 'mother', 'unspecified'], format_func=v)
            submit = st.form_submit_button('Create link')
        if submit:
            require_admin()
            a, b = labels[first], labels[second]
            if a == b:
                st.error('Choose two different people.')
            else:
                candidate = canonical_link(a, b, kind, role if kind == 'parent' and role != 'unspecified' else '')
                try:
                    current = fetch_all('links', ['kind', 'a', 'b'])
                    edges = [(l['a'], l['b']) for l in current if l['kind'] == 'parent']
                    if kind == 'parent' and follows(b, a, edges):
                        st.error('This would create an ancestry cycle.')
                    elif insert_link_if_missing(candidate, current):
                        done('Relationship added.')
                    else:
                        st.info('Relationship already exists.')
                except Exception as exc:
                    st.error(f'Unable to create link: {exc}')
    st.divider()
    st.subheader('Set Father / Mother for existing parent links')
    parents = [l for l in links if l['kind'] == 'parent' and l['a'] in by_id and l['b'] in by_id]
    if parents:
        idx = st.selectbox('Existing parent-child link', range(len(parents)),
                           format_func=lambda i: link_label(parents[i], by_id))
        l = parents[idx]
        roles = ['', 'father', 'mother']
        current_role = l.get('parent_role') or ''
        new_role = st.selectbox('Identify parent as', roles,
            index=roles.index(current_role) if current_role in roles else 0,
            format_func=lambda x: v(x) if x else v('unspecified'))
        if st.button('Save parent type'):
            require_admin()
            try:
                sb.table('links').update({'parent_role': new_role}).eq('a', l['a']).eq('b', l['b']).eq('kind', 'parent').execute()
                done('Parent type updated.')
            except Exception as exc:
                st.error(str(exc))
    else:
        st.info('No parent-child links to update.')

elif page == 'Unlink Relatives':
    st.subheader('Remove an incorrect relationship')
    st.info('Removing a relationship does not delete either member.')
    valid = [l for l in links if l['a'] in by_id and l['b'] in by_id]
    if not valid:
        st.info('No relationships are recorded.')
    else:
        person = st.selectbox('Filter relationships by member', ['All members'] + label_list)
        pid = labels.get(person)
        visible = [l for l in valid if pid is None or pid in (l['a'], l['b'])]
        if visible:
            idx = st.selectbox('Existing relationship to remove', range(len(visible)),
                               format_func=lambda i: link_label(visible[i], by_id))
            l = visible[idx]
            confirm = st.checkbox('I confirm I want to remove only this relationship.')
            if st.button('Remove Relationship', disabled=not confirm):
                require_admin()
                try:
                    response = sb.table('links').delete().eq('a', l['a']).eq('b', l['b']).eq('kind', l['kind']).execute()
                    if response.data:
                        done('Relationship removed.')
                    else:
                        st.warning('Relationship no longer exists.')
                except Exception as exc:
                    st.error(str(exc))
        else:
            st.warning('No relationships found for this member.')

elif page == 'Edit Member / Photo':
    if not label_list:
        st.info('Add a member first.')
    else:
        chosen = st.selectbox('Person to update', label_list)
        p = by_id[labels[chosen]]
        with st.form('edit'):
            name = st.text_input('Full name', value=p.get('name') or '')
            branch = st.text_input('Branch', value=p.get('branch') or '')
            prof = st.text_input('Profession', value=p.get('profession') or '')
            bio_hi = st.text_area('📖 जीवन परिचय (हिंदी)', value=p.get('bio_hi') or '')
            if not p.get('bio_hi') and biography_text(p):
                st.caption('Older biography exists in another column and remains preserved.')
            notes = st.text_area('Notes', value=p.get('notes') or '')
            birth = st.text_input('Birth year', value=str(p.get('birth_year') or ''))
            statuses = ['Unknown', 'Living', 'Deceased']
            status = st.selectbox('Life status', statuses,
                index=statuses.index(p.get('status')) if p.get('status') in statuses else 0, format_func=v)
            image = st.file_uploader('Photograph JPG/PNG, under 2 MB', type=['jpg', 'jpeg', 'png'])
            submit = st.form_submit_button('Save changes')
        if submit:
            require_admin()
            if not name.strip():
                st.error('Name required')
            elif birth.strip() and (not birth.strip().isdigit() or not 1000 <= int(birth.strip()) <= 2200):
                st.error('Enter a valid year or leave blank')
            elif image and image.size > 2_000_000:
                st.error('Photo must be under 2 MB')
            else:
                filename, uploaded = p.get('photo'), False
                if image:
                    try:
                        filename = upload_photo(image, p['id'])
                        uploaded = True
                    except (UnidentifiedImageError, OSError, ValueError):
                        st.error('Invalid image file')
                        st.stop()
                    except Exception as exc:
                        st.error(f'Photo upload failed: {exc}')
                        st.stop()
                try:
                    sb.table('people').update({'name': name.strip(), 'branch': branch.strip(),
                        'profession': prof.strip(), 'bio_hi': bio_hi.strip(), 'notes': notes.strip(),
                        'birth_year': birth.strip(), 'status': status, 'photo': filename}).eq('id', p['id']).execute()
                    if uploaded and p.get('photo') and p['photo'] != filename:
                        try:
                            sb.storage.from_(BUCKET).remove([p['photo']])
                        except Exception:
                            logging.exception('Old photo cleanup failed')
                    done('Member changes saved.')
                except Exception as exc:
                    st.error(f'Could not save changes: {exc}')

elif page == 'Delete Member':
    st.header('Delete Family Member')
    st.warning('Deleting a member also removes their recorded relationships.')
    if not label_list:
        st.info('No members to delete.')
    else:
        selected = st.selectbox('Select Member to Delete', label_list)
        pid = labels[selected]
        st.write(by_id[pid]['name'])
        confirm = st.checkbox('Yes, I want to permanently delete this member')
        if st.button('Delete Member', disabled=not confirm):
            require_admin()
            try:
                sb.table('links').delete().eq('a', pid).execute()
                sb.table('links').delete().eq('b', pid).execute()
                response = sb.table('people').delete().eq('id', pid).execute()
                if not response.data:
                    st.warning('Member was not deleted. Check database permissions.')
                else:
                    if by_id[pid].get('photo'):
                        try:
                            sb.storage.from_(BUCKET).remove([by_id[pid]['photo']])
                        except Exception:
                            logging.exception('Photo cleanup failed')
                    done('Member deleted successfully!')
            except Exception as exc:
                st.error(f'Could not delete member: {exc}')

elif page == 'Export CSV':
    require_admin()
    for title, rows, cols in [
        ('Members', people, ['id', 'name', 'branch', 'notes', 'profession', 'bio', 'bio_hi', 'bio_mr', 'birth_year', 'status', 'photo']),
        ('Links', links, ['a', 'b', 'kind', 'parent_role'])
    ]:
        out = io.StringIO()
        writer = csv.DictWriter(out, fieldnames=cols, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)
        st.download_button('Download ' + title + ' CSV', out.getvalue(),
                           file_name=f'sandu_{title.lower()}.csv', mime='text/csv')
    st.warning('CSV does not include photo bytes. Back up Supabase Storage separately.')

elif page == 'Pending Details':
    require_admin()
    st.subheader('Members with missing details')
    pending = [p for p in people if not p.get('branch') or not p.get('profession')
               or not p.get('birth_year') or not biography_text(p) or p.get('status') == 'Unknown']
    if not pending:
        st.success('No incomplete member profiles found.')
    for p in pending:
        missing = [name for name, value in [('Branch', p.get('branch')),
            ('Profession', p.get('profession')), ('Birth year', p.get('birth_year')),
            ('Biography', biography_text(p)),
            ('Life status', '' if p.get('status') == 'Unknown' else p.get('status'))] if not value]
        st.warning(f'{p["name"]} [{p["id"]}]: {", ".join(missing)}')

st.sidebar.divider()
st.sidebar.caption('Family-only application. Use individual accounts and access policies before wider publication.')
