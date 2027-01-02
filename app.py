import csv
import hmac
import io
import logging
import uuid

import streamlit as st
from PIL import Image, UnidentifiedImageError
from supabase import create_client
from sandu_ai import show_sandu_chatbot

st.set_page_config(page_title='Sandu Sena Family', page_icon='🌳', layout='wide')
st.markdown("""
<style>

/* Premium AI Assistant Button */
.st-key-sandu_ai_button button {
    background: #111827 !important;
    color: #FFFFFF !important;
    border: 2px solid #374151 !important;
    border-radius: 14px !important;

    font-size: 18px !important;
    font-weight: 900 !important;
    letter-spacing: 0.5px !important;

    padding: 14px 24px !important;
    min-height: 55px !important;

    box-shadow: 0 4px 12px rgba(0,0,0,0.25) !important;
}

/* Make text and icon bold */
.st-key-sandu_ai_button button p {
    color: #FFFFFF !important;
    font-size: 18px !important;
    font-weight: 900 !important;
}

/* Hover effect */
.st-key-sandu_ai_button button:hover {
    background: #1F2937 !important;
    border-color: #10B981 !important;
    color: #FFFFFF !important;
    transform: translateY(-2px);
    transition: all 0.2s ease;
}

/* Focus effect */
.st-key-sandu_ai_button button:focus-visible {
    outline: 3px solid #10B981 !important;
    outline-offset: 3px;
}

</style>
""", unsafe_allow_html=True)
for key in ('SUPABASE_URL', 'SUPABASE_KEY', 'ADMIN_PASSWORD', 'OWNER_PASSWORD'):
    if not st.secrets.get(key):
        st.error(f'Missing secret: {key}')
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
        else:
            st.error('Incorrect password')
    st.stop()

st.sidebar.caption('💻 Developed by Rafiq Shaikh')
if st.sidebar.button('Sign out'):
    st.session_state.update(authenticated=False, is_admin=False)
    st.session_state.pop('sandu_chat_history', None)
    st.session_state.pop('owner_password', None)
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
            else:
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
lang = {'English': 'en', 'हिंदी': 'hi', 'मराठी': 'mr'}[language]
UI = {
    'Family Tree': ('वंश वृक्ष', 'वंशवृक्ष'), 'Find a Person': ('व्यक्ति खोजें', 'व्यक्ती शोधा'),
    'Add Member': ('सदस्य जोड़ें', 'सदस्य जोडा'), 'Link Relatives': ('रिश्ते जोड़ें', 'नाती जोडा'),
    'Unlink Relatives': ('रिश्ते हटाएँ', 'नाती काढा'),
    'Edit Member / Photo': ('सदस्य / फोटो संपादित करें', 'सदस्य / फोटो संपादित करा'),
    'Delete Member': ('सदस्य हटाएँ', 'सदस्य हटवा'), 'Export CSV': ('CSV डाउनलोड करें', 'CSV डाउनलोड करा'),
    'Pending Details': ('अधूरी जानकारी', 'अपूर्ण माहिती'), 'Menu': ('मेनू', 'मेनू'),
    'Members': ('सदस्य', 'सदस्य'), 'Parent-child links': ('माता-पिता और बच्चे के रिश्ते', 'पालक-मूल संबंध'),
    'Marriages': ('विवाह', 'विवाह'), 'View family': ('परिवार देखें', 'कुटुंब पाहा'),
    'Entire family': ('पूरा परिवार', 'संपूर्ण कुटुंब'), 'Legend:': ('संकेत:', 'संकेत:'),
    'Search name, profession, or family branch': ('नाम, पेशा या शाखा खोजें', 'नाव, व्यवसाय किंवा शाखा शोधा'),
    'matches': ('परिणाम', 'निकाल'), 'Branch:': ('शाखा:', 'शाखा:'),
    'Profession:': ('पेशा:', 'व्यवसाय:'), 'Birth year:': ('जन्म वर्ष:', 'जन्म वर्ष:'),
    'Life status:': ('जीवन स्थिति:', 'जीवन स्थिती:'), 'Father:': ('पिता:', 'वडील:'),
    'Mother:': ('माता:', 'आई:'), 'Spouse(s):': ('जीवनसाथी:', 'जोडीदार:'),
    'Children:': ('बच्चे:', 'मुले:'), 'Notes:': ('टिप्पणियाँ:', 'नोंदी:'),
    'No photograph': ('फोटो उपलब्ध नहीं', 'फोटो उपलब्ध नाही'),
    'Photograph unavailable': ('फोटो उपलब्ध नहीं', 'फोटो उपलब्ध नाही'),
    'Not recorded': ('दर्ज नहीं', 'नोंद नाही'), 'Unknown': ('अज्ञात', 'अज्ञात'),
    'Full name *': ('पूरा नाम *', 'पूर्ण नाव *'), 'Family branch': ('परिवार शाखा', 'कुटुंब शाखा'),
    'Profession': ('पेशा', 'व्यवसाय'), 'Life status': ('जीवन स्थिति', 'जीवन स्थिती'),
    'Living': ('जीवित', 'हयात'), 'Deceased': ('दिवंगत', 'दिवंगत'),
    'Add member': ('सदस्य जोड़ें', 'सदस्य जोडा'),
    'Create a relationship': ('रिश्ता बनाएँ', 'नाते तयार करा'),
    'Person A (parent if parent-child)': ('व्यक्ति A (माता-पिता)', 'व्यक्ती A (पालक)'),
    'Person B (child if parent-child)': ('व्यक्ति B (बच्चा)', 'व्यक्ती B (मूल)'),
    'Relationship': ('रिश्ता', 'नाते'), 'Parent → Child': ('माता-पिता → बच्चा', 'पालक → मूल'),
    'Marriage / Spouse': ('विवाह / जीवनसाथी', 'विवाह / जोडीदार'),
    'Sibling': ('भाई-बहन', 'भावंड'),
    'Parent type (only for Parent → Child)': ('माता-पिता का प्रकार', 'पालक प्रकार'),
    'father': ('पिता', 'वडील'), 'mother': ('माता', 'आई'),
    'unspecified': ('अनिर्दिष्ट', 'नमूद नाही'), 'Create link': ('रिश्ता जोड़ें', 'नाते जोडा'),
    'Set Father / Mother for existing parent links': ('मौजूदा रिश्ते में पिता / माता चुनें', 'विद्यमान नात्यात वडील / आई निवडा'),
    'Existing parent-child link': ('मौजूदा रिश्ता', 'विद्यमान नाते'),
    'Identify parent as': ('माता-पिता का प्रकार', 'पालक ओळखा'),
    'Save parent type': ('माता-पिता का प्रकार सहेजें', 'पालक प्रकार जतन करा'),
    'Remove an incorrect relationship': ('गलत रिश्ता हटाएँ', 'चुकीचे नाते काढा'),
    'Filter relationships by member': ('सदस्य के अनुसार रिश्ते', 'सदस्यानुसार नाती'),
    'All members': ('सभी सदस्य', 'सर्व सदस्य'),
    'Existing relationship to remove': ('हटाने वाला रिश्ता', 'काढायचे नाते'),
    'I confirm I want to remove only this relationship.': ('मैं केवल यह रिश्ता हटाने की पुष्टि करता/करती हूँ।', 'मी फक्त हे नाते काढण्याची पुष्टी करतो/करते.'),
    'Remove Relationship': ('रिश्ता हटाएँ', 'नाते काढा'),
    'Person to update': ('सदस्य चुनें', 'सदस्य निवडा'),
    'Full name': ('पूरा नाम', 'पूर्ण नाव'), 'Branch': ('शाखा', 'शाखा'),
    'Notes': ('टिप्पणियाँ', 'नोंदी'), 'Birth year': ('जन्म वर्ष', 'जन्म वर्ष'),
    'Photograph JPG/PNG, under 2 MB': ('फोटो JPG/PNG, 2 MB से कम', 'फोटो JPG/PNG, 2 MB पेक्षा कमी'),
    'Save changes': ('बदलाव सहेजें', 'बदल जतन करा'),
    'Delete Family Member': ('सदस्य हटाएँ', 'सदस्य हटवा'),
    'Select Member to Delete': ('हटाने के लिए सदस्य चुनें', 'हटवण्यासाठी सदस्य निवडा'),
    'Yes, I want to permanently delete this member': ('हाँ, इस सदस्य को स्थायी रूप से हटाएँ', 'होय, हा सदस्य कायमचा हटवा'),
    'Download Members CSV': ('सदस्य CSV डाउनलोड करें', 'सदस्य CSV डाउनलोड करा'),
    'Download Links CSV': ('रिश्ते CSV डाउनलोड करें', 'नाती CSV डाउनलोड करा'),
    'Members with missing details': ('अधूरी जानकारी वाले सदस्य', 'अपूर्ण माहिती असलेले सदस्य'),
    'No members yet. Use Add Member to start the family tree.': ('अभी कोई सदस्य नहीं। सदस्य जोड़ें।', 'अद्याप सदस्य नाहीत. सदस्य जोडा.'),
    'No relationships are recorded.': ('कोई रिश्ता दर्ज नहीं है।', 'कोणतेही नाते नोंदलेले नाही.'),
    'No members to delete.': ('हटाने के लिए सदस्य नहीं हैं।', 'हटवण्यासाठी सदस्य नाहीत.'),
    'Add a member first.': ('पहले सदस्य जोड़ें।', 'आधी सदस्य जोडा.'),
    'No parent-child links to update.': ('बदलने के लिए माता-पिता के रिश्ते नहीं हैं।', 'बदलण्यासाठी पालक-मूल संबंध नाहीत.'),
    'No incomplete member profiles found.': ('कोई अधूरी प्रोफ़ाइल नहीं मिली।', 'अपूर्ण प्रोफाइल आढळली नाही.'),
}


def v(text):
    text = str(text or '')
    return text if lang == 'en' or text not in UI else UI[text][0 if lang == 'hi' else 1]


def biography_text(p):
    return next((str(p[k]).strip() for k in ('bio_hi', 'bio', 'bio_mr')
                 if p.get(k) and str(p[k]).strip()), '')


def show_biography(p):
    st.write('**📖 जीवन परिचय:**')
    text = biography_text(p)
    if text:
        st.write(text)
    else:
        st.info('जीवन परिचय उपलब्ध नहीं है।')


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


def esc(text):
    return str(text).replace('\\', '\\\\').replace('"', '\\"').replace('\n', ' ')


def graph(people, links, focus=None):
    nodes = {p['id'] for p in people}
    if focus:
        nodes = {focus}
        for link in links:
            if focus in (link['a'], link['b']):
                nodes.update((link['a'], link['b']))
    lines = ['digraph G {', 'rankdir=TB;', 'graph [bgcolor="transparent",nodesep=0.45,ranksep=0.7];',
             'node [shape=box,style="rounded,filled",fontname="Arial",fillcolor="#e6f3f2",color="#167a7f"];',
             'edge [color="#64748b",fontname="Arial"];']
    for p in people:
        if p['id'] in nodes:
            color = '#fff0e4' if p.get('status') == 'Deceased' else '#e6f3f2'
            lines.append(f'"{esc(p["id"])}" [label="{esc(p["name"])}",fillcolor="{color}"];')
    for link in links:
        if link['a'] in nodes and link['b'] in nodes:
            if link['kind'] == 'parent':
                lines.append(f'"{esc(link["a"])}" -> "{esc(link["b"])}" [label="parent"];')
            else:
                lines.append(f'"{esc(link["a"])}" -> "{esc(link["b"])}" [style=dashed,dir=none,constraint=false,label="{esc(link["kind"])}"];')
    return '\n'.join(lines + ['}'])


def canonical_link(a, b, kind, parent_role=''):
    if kind in ('spouse', 'sibling'):
        a, b = sorted((a, b))
    return {'a': a, 'b': b, 'kind': kind, 'parent_role': parent_role if kind == 'parent' else ''}


def link_exists(a, b, kind, existing):
    return any(l.get('kind') == kind and ((l.get('a') == a and l.get('b') == b) or
               (kind in ('spouse', 'sibling') and l.get('a') == b and l.get('b') == a)) for l in existing)


def insert_link_if_missing(link, existing):
    if link_exists(link['a'], link['b'], link['kind'], existing):
        return False
    sb.table('links').insert(link).execute()
    existing.append(link)
    return True


def link_label(link, people_by_id):
    a, b = people_by_id[link['a']]['name'], people_by_id[link['b']]['name']
    return f'{a} [{link["a"]}] → {b} [{link["b"]}] ({link.get("parent_role") or link["kind"]})'


def upload_photo(image, pid):
    require_admin()
    raw = image.getvalue()
    Image.open(io.BytesIO(raw)).verify()
    converted = Image.open(io.BytesIO(raw)).convert('RGB')
    converted.thumbnail((1200, 1200))
    out = io.BytesIO()
    converted.save(out, 'JPEG', quality=85)
    name = f'{pid}_{uuid.uuid4().hex[:12]}.jpg'
    sb.storage.from_(BUCKET).upload(path=name, file=out.getvalue(),
                                   file_options={'content-type': 'image/jpeg', 'upsert': 'false'})
    return name


@st.cache_data(ttl=3600, max_entries=100, show_spinner=False)
def get_photo(filename):
    return sb.storage.from_(BUCKET).download(filename)


def show_photo(filename):
    if not filename:
        st.caption(v('No photograph'))
        return
    try:
        st.image(get_photo(filename), width=170)
    except Exception:
        st.caption(v('Photograph unavailable'))


def done(message):
    load_family_data.clear()
    st.session_state['notice'] = message
    st.rerun()


def show_person_profile(p, links, by_id):
    st.subheader(f'📖 {p["name"]}')
    if st.button('⬅ Back to Family Tree'):
        st.session_state.pop('tree_person_id', None)
        st.rerun()
    left, right = st.columns([1, 3])
    with left:
        show_photo(p.get('photo'))
    with right:
        for title, value in [('Branch:', p.get('branch')), ('Profession:', p.get('profession'))]:
            st.write('**' + v(title) + '**', value or v('Not recorded'))
        show_biography(p)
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
            st.caption(v('Notes:') + ' ' + p['notes'])


try:
    people, links = load_family_data()
except Exception as exc:
    st.error('Could not load Supabase records. Check tables, permissions and secrets.')
    st.exception(exc)
    st.stop()
by_id = {p['id']: p for p in people}
labels = {f'{p["name"]} [{p["id"]}]': p['id'] for p in people}
label_list = list(labels)

# The assistant is positioned at the top right on every authenticated page.
st.markdown("""
<style>
/* Sandu Sena AI button */
.st-key-sandu_ai_button button {
    background-color: #14532D !important;
    color: white !important;
    border: 2px solid #D4AF37 !important;
    border-radius: 12px !important;
    font-weight: 700 !important;
    font-size: 16px !important;
    padding: 12px 20px !important;
}

.st-key-sandu_ai_button button:hover {
    background-color: #166534 !important;
    color: #FFD700 !important;
    border-color: #FFD700 !important;
}
</style>
""", unsafe_allow_html=True)
header_left, header_right = st.columns([3, 1], vertical_alignment='top')
with header_left:
    st.title('🌳 Sandu Sena | Family Heritage')
    st.caption('💻 Developed & Designed by Rafiq Shaikh')
with header_right:
   with st.popover(
    '🤖 Ai परिवार',
    use_container_width=True,
    key='sandu_ai_button'
):
    show_sandu_chatbot(people, links, compact=True)

if 'notice' in st.session_state:
    st.success(st.session_state.pop('notice'))
viewer_menu = ['Family Tree', 'Find a Person']
admin_menu = ['Family Tree', 'Find a Person', 'Add Member', 'Link Relatives', 'Unlink Relatives',
              'Edit Member / Photo', 'Delete Member', 'Export CSV', 'Pending Details']
admin_pages = set(admin_menu) - set(viewer_menu)
menu = admin_menu if st.session_state.get('is_admin', False) else viewer_menu
page = st.sidebar.radio(v('Menu'), menu, format_func=v)
if page in admin_pages:
    require_admin()
if st.session_state.get('is_admin', False) and st.sidebar.button('🔄 Refresh Family Data'):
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
        selected = st.selectbox(
          v('View family'),
    ['Entire family'] + label_list,
    index=0,
    format_func=lambda s: v(s) if s == 'Entire family' else s
)
        if people:
            focus = labels[selected] if selected != 'Entire family' else None
            st.graphviz_chart(graph(people, links, focus), use_container_width=True)
            st.caption('📖 Select a member below to open their biography.')
            # Native Graphviz charts do not report clicked nodes to Python.
            visible_ids = {p['id'] for p in people}
            if focus:
                visible_ids = {focus}
                for l in links:
                    if focus in (l['a'], l['b']):
                        visible_ids.update((l['a'], l['b']))
            choices = [p for p in people if p['id'] in visible_ids]
            if choices:
                person = st.selectbox('Open biography', choices, format_func=lambda p: p['name'] + ' [' + p['id'] + ']')
                if st.button('📖 View biography'):
                    st.session_state['tree_person_id'] = person['id']
                    st.rerun()
        else:
            st.info(v('No members yet. Use Add Member to start the family tree.'))
        st.caption(v('Legend:') + ' Solid arrow = parent → child; dashed = spouse or sibling.')

elif page == 'Find a Person':
    q = st.text_input(v('Search name, profession, or family branch'),
                      placeholder='Enter a name, profession or branch...').strip().casefold()
    if not q:
        st.info('🔎 Enter a name to search family members.')
    else:
        matches = [p for p in people if q in ' '.join(str(p.get(k) or '')
                   for k in ('name', 'profession', 'branch')).casefold()]
        st.write(len(matches), v('matches'))
        if matches:
            choices = {f'{p["name"]} [{p["id"]}]': p for p in matches}
            p = choices[st.selectbox('Select family member', list(choices))]
            show_person_profile(p, links, by_id)

elif page == 'Add Member':
    st.subheader('➕ Add a family member')
    st.caption('Select existing relatives. Relationships are created when you save the member.')
    none = 'Not selected'
    options = [none] + label_list
    with st.form('add'):
        name = st.text_input(v('Full name *'))
        branch = st.text_input(v('Family branch'))
        profession = st.text_input(v('Profession'))
        bio_hi = st.text_area('📖 जीवन परिचय (हिंदी)')
        status = st.selectbox(v('Life status'), ['Unknown', 'Living', 'Deceased'], format_func=v)
        st.markdown('#### 🌳 Family relationships (optional)')
        left, right = st.columns(2)
        with left:
            father = st.selectbox('👨 Father', options)
            mother = st.selectbox('👩 Mother', options)
            spouse = st.selectbox('💍 Spouse', options)
        with right:
            existing_child = st.selectbox('👶 Existing child (new member is parent)', options)
            parent_role = st.selectbox('Parent role for existing child', ['unspecified', 'father', 'mother'], format_func=v)
            siblings = st.multiselect('🤝 Existing siblings (select multiple)', label_list)
        submit = st.form_submit_button(v('Add member'))
    if submit:
        require_admin()
        selections = [x for x in (father, mother, spouse, existing_child) if x != none]
        if not name.strip():
            st.error('Name required')
        elif len(set(selections)) != len(selections):
            st.error('Select different people for each relationship.')
        elif set(siblings).intersection(selections):
            st.error('A selected sibling cannot also be a parent, spouse, or child.')
        else:
            pid = 'P' + uuid.uuid4().hex[:16].upper()
            planned = []
            if father != none:
                planned.append(canonical_link(labels[father], pid, 'parent', 'father'))
            if mother != none:
                planned.append(canonical_link(labels[mother], pid, 'parent', 'mother'))
            if spouse != none:
                planned.append(canonical_link(pid, labels[spouse], 'spouse'))
            if existing_child != none:
                planned.append(canonical_link(pid, labels[existing_child], 'parent', '' if parent_role == 'unspecified' else parent_role))
            for sibling in siblings:
                planned.append(canonical_link(pid, labels[sibling], 'sibling'))
            try:
                current_links = fetch_all('links', ['kind', 'a', 'b'])
                edges = [(l['a'], l['b']) for l in current_links if l['kind'] == 'parent']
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
                added, skipped, failed = 0, 0, []
                for link in planned:
                    try:
                        if insert_link_if_missing(link, current_links):
                            added += 1
                        else:
                            skipped += 1
                    except Exception:
                        logging.exception('Failed link for member %s', pid)
                        failed.append(link['kind'])
                if failed:
                    load_family_data.clear()
                    st.error(f'Member {name} [{pid}] was created, but these links failed: {", ".join(failed)}. Complete them in Link Relatives.')
                else:
                    done(f'Added {name} [{pid}] with {added} link(s); {skipped} duplicate(s) skipped.')

elif page == 'Link Relatives':
    st.subheader(v('Create a relationship'))
    if len(label_list) < 2:
        st.info('Add at least two family members before linking them.')
    else:
        with st.form('link'):
            first = st.selectbox(v('Person A (parent if parent-child)'), label_list)
            second = st.selectbox(v('Person B (child if parent-child)'), label_list, index=1)
            kind = st.selectbox(v('Relationship'), ['parent', 'spouse', 'sibling'],
                                format_func=lambda x: v({'parent': 'Parent → Child', 'spouse': 'Marriage / Spouse', 'sibling': 'Sibling'}[x]))
            role = st.selectbox(v('Parent type (only for Parent → Child)'), ['father', 'mother', 'unspecified'], format_func=v)
            submit = st.form_submit_button(v('Create link'))
        if submit:
            require_admin()
            a, b = labels[first], labels[second]
            if a == b:
                st.error('Choose two different people.')
            else:
                candidate = canonical_link(a, b, kind, role if kind == 'parent' and role != 'unspecified' else '')
                try:
                    current_links = fetch_all('links', ['kind', 'a', 'b'])
                    edges = [(l['a'], l['b']) for l in current_links if l['kind'] == 'parent']
                    if kind == 'parent' and follows(b, a, edges):
                        st.error('This would create an ancestry cycle.')
                    elif insert_link_if_missing(candidate, current_links):
                        done('Relationship added.')
                    else:
                        st.info('This relationship already exists. No duplicate was created.')
                except Exception as exc:
                    st.warning(f'Duplicate or invalid link: {exc}')
    st.divider()
    st.subheader(v('Set Father / Mother for existing parent links'))
    parents = [l for l in links if l['kind'] == 'parent' and l['a'] in by_id and l['b'] in by_id]
    if parents:
        idx = st.selectbox(v('Existing parent-child link'), range(len(parents)), format_func=lambda i: link_label(parents[i], by_id))
        l = parents[idx]
        roles = ['', 'father', 'mother']
        current = l.get('parent_role', '')
        new_role = st.selectbox(v('Identify parent as'), roles,
                                index=roles.index(current) if current in roles else 0,
                                format_func=lambda x: v(x) if x else v('unspecified'))
        if st.button(v('Save parent type')):
            require_admin()
            try:
                sb.table('links').update({'parent_role': new_role}).eq('a', l['a']).eq('b', l['b']).eq('kind', 'parent').execute()
                done('Parent type updated.')
            except Exception as exc:
                st.error(str(exc))
    else:
        st.info(v('No parent-child links to update.'))

elif page == 'Unlink Relatives':
    st.subheader(v('Remove an incorrect relationship'))
    st.info('Removing a relationship does not delete either family member.')
    valid_links = [l for l in links if l['a'] in by_id and l['b'] in by_id]
    if not valid_links:
        st.info(v('No relationships are recorded.'))
    else:
        person = st.selectbox(v('Filter relationships by member'), ['All members'] + label_list, format_func=v)
        pid = labels.get(person)
        visible = [l for l in valid_links if pid is None or pid in (l['a'], l['b'])]
        if not visible:
            st.warning('No relationships found for this member.')
        else:
            idx = st.selectbox(v('Existing relationship to remove'), range(len(visible)),
                               format_func=lambda i: link_label(visible[i], by_id))
            l = visible[idx]
            st.write(link_label(l, by_id))
            confirm = st.checkbox(v('I confirm I want to remove only this relationship.'))
            if st.button(v('Remove Relationship'), disabled=not confirm):
                require_admin()
                try:
                    response = sb.table('links').delete().eq('a', l['a']).eq('b', l['b']).eq('kind', l['kind']).execute()
                    if response.data:
                        done('Relationship removed.')
                    else:
                        st.warning('Relationship no longer exists.')
                except Exception as exc:
                    st.error(str(exc))

elif page == 'Edit Member / Photo':
    if not label_list:
        st.info(v('Add a member first.'))
    else:
        chosen = st.selectbox(v('Person to update'), label_list)
        p = by_id[labels[chosen]]
        with st.form('edit'):
            name = st.text_input(v('Full name'), value=p.get('name') or '')
            branch = st.text_input(v('Branch'), value=p.get('branch') or '')
            prof = st.text_input(v('Profession'), value=p.get('profession') or '')
            bio_hi = st.text_area('📖 जीवन परिचय (हिंदी)', value=p.get('bio_hi') or '')
            if not p.get('bio_hi') and biography_text(p):
                st.caption('Older biography exists in another column and remains preserved.')
            notes = st.text_area(v('Notes'), value=p.get('notes') or '')
            birth = st.text_input(v('Birth year'), value=str(p.get('birth_year') or ''))
            statuses = ['Unknown', 'Living', 'Deceased']
            status = st.selectbox(v('Life status'), statuses,
                                  index=statuses.index(p.get('status')) if p.get('status') in statuses else 0, format_func=v)
            image = st.file_uploader(v('Photograph JPG/PNG, under 2 MB'), type=['jpg', 'jpeg', 'png'])
            submit = st.form_submit_button(v('Save changes'))
        if submit:
            require_admin()
            if not name.strip():
                st.error('Name is required')
            elif birth.strip() and (not birth.strip().isdigit() or not 1000 <= int(birth.strip()) <= 2200):
                st.error('Enter a valid year or leave blank')
            elif image and image.size > 2_000_000:
                st.error('Photo must be under 2 MB')
            else:
                filename = p.get('photo')
                uploaded = False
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
    st.header(v('Delete Family Member'))
    st.warning('Deleting a member may be blocked if relationships still reference them.')
    if not label_list:
        st.info(v('No members to delete.'))
    else:
        selected = st.selectbox(v('Select Member to Delete'), label_list)
        pid = labels[selected]
        st.write(by_id[pid]['name'])
        confirm = st.checkbox(v('Yes, I want to permanently delete this member'))
        if st.button(v('Delete Member'), disabled=not confirm):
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
        st.download_button(v('Download ' + title + ' CSV'), out.getvalue(),
                           file_name=f'sandu_{title.lower()}.csv', mime='text/csv')
    st.warning('CSV does not include photo bytes. Back up Supabase Storage separately.')

elif page == 'Pending Details':
    require_admin()
    st.subheader(v('Members with missing details'))
    pending = [p for p in people if not p.get('branch') or not p.get('profession')
               or not p.get('birth_year') or not biography_text(p) or p.get('status') == 'Unknown']
    if not pending:
        st.success(v('No incomplete member profiles found.'))
    for p in pending:
        missing = [name for name, value in [('Branch', p.get('branch')),
                   ('Profession', p.get('profession')), ('Birth year', p.get('birth_year')),
                   ('Biography', biography_text(p)),
                   ('Life status', '' if p.get('status') == 'Unknown' else p.get('status'))] if not value]
        st.warning(f'{p["name"]} [{p["id"]}]: {", ".join(v(x) for x in missing)}')

st.sidebar.divider()
st.sidebar.caption('Family-only application. Use individual accounts and access policies before wider publication.')
