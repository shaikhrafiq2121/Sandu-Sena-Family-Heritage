"""Sandu Sena family assistant: Supabase member lookup and public web search.
No database writes. Family details are never included in public web queries.
"""
import re
import unicodedata
from urllib.parse import quote_plus

import streamlit as st


def _normalize(value):
    text = unicodedata.normalize('NFKC', str(value or '')).casefold()
    return ' '.join(re.findall(r'[^\W_]+', text, flags=re.UNICODE))


def _bio(person):
    for column in ('bio_hi', 'bio', 'bio_mr'):
        text = str(person.get(column) or '').strip()
        if text:
            return text
    return ''


def _find_members(question, people):
    """Exact name first, then longest name in question, then cautious token matching."""
    q = _normalize(question)
    if not q:
        return []
    # Exact names always beat short names that happen to be substrings.
    exact = [p for p in people if _normalize(p.get('name')) == q]
    if exact:
        return exact
    embedded = [p for p in people if _normalize(p.get('name')) and
                f' {_normalize(p.get("name"))} ' in f' {q} ']
    if embedded:
        longest = max(len(_normalize(p.get('name')).split()) for p in embedded)
        embedded = [p for p in embedded if len(_normalize(p.get('name')).split()) == longest]
        longest_chars = max(len(_normalize(p.get('name'))) for p in embedded)
        return [p for p in embedded if len(_normalize(p.get('name'))) == longest_chars]
    # For questions like "tell me about yasin sandu", prefer a distinctive
    # multi-token match. Avoid guessing on only a common surname.
    ignore = {'who', 'is', 'what', 'tell', 'me', 'about', 'please', 'family',
              'person', 'biography', 'bio', 'of', 'the', 'our', 'children',
              'father', 'mother', 'wife', 'husband', 'spouse', 'and', 'ka',
              'ki', 'ke', 'hai', 'kon', 'batao'}
    terms = set(q.split()) - ignore
    if not terms:
        return []
    ranked = []
    for p in people:
        name_terms = set(_normalize(p.get('name')).split())
        common = terms & name_terms
        if len(common) >= 2 and len(common) >= min(2, len(name_terms)):
            ranked.append((len(common), len(common) / max(1, len(name_terms)), p))
    if not ranked:
        return []
    best = max((count, ratio) for count, ratio, _ in ranked)
    return [p for count, ratio, p in ranked if (count, ratio) == best]


def _profile(person, links, by_id):
    pid = person['id']
    lines = [f"### 📖 {person.get('name', 'Family member')}"]
    bio = _bio(person)
    lines.append('**जीवन परिचय / Biography:**\n\n' + (bio or 'Not recorded in the family database.'))
    for title, key in [('Profession', 'profession'), ('Family branch', 'branch'),
                       ('Birth year', 'birth_year'), ('Life status', 'status')]:
        lines.append(f'**{title}:** {person.get(key) or "Not recorded"}')
    parents = [l for l in links if l.get('kind') == 'parent' and l.get('b') == pid]
    fathers = [by_id[l['a']]['name'] for l in parents
               if l.get('parent_role') == 'father' and l.get('a') in by_id]
    mothers = [by_id[l['a']]['name'] for l in parents
               if l.get('parent_role') == 'mother' and l.get('a') in by_id]
    children = [by_id[l['b']]['name'] for l in links
                if l.get('kind') == 'parent' and l.get('a') == pid and l.get('b') in by_id]
    spouses = []
    for l in links:
        if l.get('kind') == 'spouse' and pid in (l.get('a'), l.get('b')):
            other = l.get('b') if l.get('a') == pid else l.get('a')
            if other in by_id:
                spouses.append(by_id[other]['name'])
    for title, names in [('Father', fathers), ('Mother', mothers),
                         ('Spouse(s)', spouses), ('Children', children)]:
        lines.append(f'**{title}:** {", ".join(dict.fromkeys(names)) or "Not recorded"}')
    if person.get('notes'):
        lines.append(f'**Notes:** {person["notes"]}')
    return '\n\n'.join(lines)


def _family_answer(question, people, links):
    matches = _find_members(question, people)
    if not matches:
        return None
    if len(matches) > 1:
        names = ', '.join(f'{p["name"]} [{p["id"]}]' for p in matches[:8])
        return 'I found multiple matching family members: ' + names + '. Please provide the full name.'
    return _profile(matches[0], links, {p['id']: p for p in people})


def _web_answer(question):
    api_key = st.secrets.get('TAVILY_API_KEY')
    if not api_key:
        return 'Web search is not configured. Add TAVILY_API_KEY to Streamlit Secrets.'
    try:
        from tavily import TavilyClient
        result = TavilyClient(api_key=str(api_key)).search(
            query=question[:400], search_depth='basic', max_results=5,
            include_answer='basic')
        answer = str(result.get('answer') or 'Here are relevant public search results:')
        sources = []
        for item in (result.get('results') or [])[:5]:
            url = str(item.get('url') or '')
            if url.startswith(('https://', 'http://')):
                title = str(item.get('title') or 'Source').replace('[', '').replace(']', '')
                snippet = str(item.get('content') or '')[:350]
                sources.append(f'- [{title}]({url}): {snippet}')
        return answer + ('\n\n**Sources**\n' + '\n'.join(sources) if sources else '')
    except Exception:
        return 'Live web search failed. Check Tavily key, package installation, and Streamlit logs.'


def show_sandu_chatbot(people=None, links=None, compact=False):
    people = people or []
    links = links or []
    if not compact:
        st.subheader('🤖 ज्ञानदीप AI')
    st.caption('Family biographies are searched first. Public web results are separate from family records.')
    mode = st.radio('Search mode', ['Family first', 'Web search'],
                    horizontal=True, key='sandu_ai_mode')
    history = st.session_state.setdefault('sandu_chat_history', [])
    for message in history[-10:]:
        with st.chat_message(message['role']):
            st.markdown(message['text'])
    with st.form('sandu_ai_form', clear_on_submit=True):
        question = st.text_input('Your question',
            placeholder='Example: Yasin Sandu Patel', key='sandu_ai_question')
        submit = st.form_submit_button('Ask AI', use_container_width=True)
    if submit and question.strip():
        query = question.strip()[:400]
        with st.spinner('Searching...'):
            if mode == 'Web search':
                answer = _web_answer(query)
            else:
                answer = _family_answer(query, people, links)
                if answer is None:
                    # Do not automatically send possible private member names to a search provider.
                    answer = ('No confident match in Sandu Sena family records. '
                              'Check the spelling or choose **Web search** for a public search.')
        history.extend([{'role': 'user', 'text': query},
                        {'role': 'assistant', 'text': answer}])
        st.rerun()
    if st.button('Clear chat', key='sandu_ai_clear'):
        st.session_state['sandu_chat_history'] = []
        st.rerun()
    st.divider()
    st.caption('Search directly on external websites')
    search = st.text_input('Google / Facebook search', key='sandu_ai_external')
    if search.strip():
        encoded = quote_plus(search.strip()[:400])
        a, b = st.columns(2)
        a.link_button('🔎 Google', f'https://www.google.com/search?q={encoded}',
                      use_container_width=True)
        b.link_button('📘 Facebook', f'https://www.facebook.com/search/top/?q={encoded}',
                      use_container_width=True)
