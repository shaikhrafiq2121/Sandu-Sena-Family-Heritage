import re
from urllib.parse import quote_plus
import streamlit as st


def _bio(p):
    return next((str(p[k]).strip() for k in ('bio_hi', 'bio', 'bio_mr') if p.get(k) and str(p[k]).strip()), '')


def _family_answer(question, people, links):
    q = question.casefold().strip()
    matches = [p for p in people if str(p.get('name', '')).casefold() in q and len(str(p.get('name', ''))) > 3]
    if not matches:
        tokens = set(re.findall(r'\w+', q)) - {'who','is','tell','me','about','what','the','of','family','children','wife','husband','father','mother'}
        scored = []
        for p in people:
            name_tokens = set(re.findall(r'\w+', str(p.get('name','')).casefold()))
            score = len(tokens & name_tokens)
            if score >= 2:
                scored.append((score, p))
        if scored:
            top = max(s for s, _ in scored)
            matches = [p for s, p in scored if s == top]
    if not matches:
        return None
    if len(matches) > 1:
        return 'I found several matching family members: ' + ', '.join(p['name'] for p in matches[:8]) + '. Please use the full name.'
    p = matches[0]
    by_id = {x['id']: x for x in people}
    pid = p['id']
    details = [f"**{p['name']}**", f"**Profession:** {p.get('profession') or 'Not recorded'}", f"**Branch:** {p.get('branch') or 'Not recorded'}"]
    bio = _bio(p)
    details.append('**Biography:** ' + (bio if bio else 'Not recorded'))
    for kind, title in [('father','Father'), ('mother','Mother')]:
        names = [by_id[l['a']]['name'] for l in links if l.get('kind') == 'parent' and l.get('b') == pid and l.get('parent_role') == kind and l.get('a') in by_id]
        details.append(f"**{title}:** {', '.join(names) if names else 'Not recorded'}")
    children = [by_id[l['b']]['name'] for l in links if l.get('kind') == 'parent' and l.get('a') == pid and l.get('b') in by_id]
    spouses = [by_id[l['b'] if l['a'] == pid else l['a']]['name'] for l in links if l.get('kind') == 'spouse' and pid in (l.get('a'), l.get('b')) and (l['b'] if l['a'] == pid else l['a']) in by_id]
    details.extend([f"**Spouse(s):** {', '.join(spouses) if spouses else 'Not recorded'}", f"**Children:** {', '.join(children) if children else 'Not recorded'}"])
    return '\n\n'.join(details)


def _web_answer(question):
    key = st.secrets.get('TAVILY_API_KEY')
    if not key:
        return 'Live web search is not configured. Add TAVILY_API_KEY to Streamlit secrets to enable it.'
    try:
        from tavily import TavilyClient
        response = TavilyClient(api_key=key).search(query=question[:400], search_depth='basic', max_results=5, include_answer='basic')
        answer = response.get('answer') or 'Here are relevant public search results:'
        results = response.get('results') or []
        sources = []
        for item in results[:5]:
            url = item.get('url', '')
            if url.startswith(('https://', 'http://')):
                sources.append(f"- [{item.get('title') or 'Source'}]({url}): {str(item.get('content') or '')[:350]}")
        return str(answer) + ('\n\n**Sources**\n' + '\n'.join(sources) if sources else '')
    except Exception:
        return 'Web search is temporarily unavailable. Try the Google search button below.'


def show_sandu_chatbot(people=None, links=None, compact=False):
    people = people or []
    links = links or []
    if not compact:
        st.subheader('🤖 Sandu Sena AI Assistant')
    st.caption('Ask about family biographies or search the public web. Public results are not verified family records.')
    mode = st.radio('Search mode', ['Family first', 'Web search'], horizontal=True, key='sandu_ai_mode')
    history = st.session_state.setdefault('sandu_chat_history', [])
    for item in history[-8:]:
        with st.chat_message(item['role']):
            st.markdown(item['text'])
    with st.form('sandu_ai_form', clear_on_submit=True):
        question = st.text_input('Your question', placeholder='Ask about a family member or anything on the web', key='sandu_ai_question')
        submitted = st.form_submit_button('Ask AI', use_container_width=True)
    if submitted and question.strip():
        q = question.strip()[:400]
        with st.spinner('Searching...'):
            answer = _family_answer(q, people, links) if mode == 'Family first' else None
            if answer is None:
                answer = _web_answer(q)
        history.extend([{'role': 'user', 'text': q}, {'role': 'assistant', 'text': answer}])
        st.rerun()
    if st.button('Clear chat', key='sandu_ai_clear'):
        st.session_state['sandu_chat_history'] = []
        st.rerun()
    st.divider()
    st.caption('Search directly on external sites')
    search = st.text_input('Google / Facebook search', key='sandu_ai_external')
    if search.strip():
        encoded = quote_plus(search.strip()[:400])
        left, right = st.columns(2)
        left.link_button('🔎 Google', f'https://www.google.com/search?q={encoded}', use_container_width=True)
        right.link_button('📘 Facebook', f'https://www.facebook.com/search/top/?q={encoded}', use_container_width=True)
