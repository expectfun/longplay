"""Build the site: posts/<slug>.md -> <slug>/index.html, plus the record at index.html

Usage: python3 build.py

Side A is the music series by date, Side B everything else. Drafts (draft: true) get a page
at their URL but stay off the record. Pages (page: true, like about) are site pages rather than
tracks: off the record, with no year, cover or track bar. slug-en is the English version of slug: it shares the
track, but isn't a track of its own. The record is built twice: in Russian at index.html and in
English at en/index.html, each linking to the posts in its own language.
"""
import glob, html, json, os, re, subprocess, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, 'src')
RESERVED = {'images', 'posts', 'src', 'en'}
WORDS_PER_MIN = 175
SITE = 'https://expectfun.github.io/longplay/'

# interface text; the printing on the turntable itself (SIDE A, 7 TRACKS, STOP) stays English in both
UI = {
    'ru': {
        'back': 'Назад к пластинке', 'tracks_nav': 'Другие треки',
        'description': 'Сборник текстов о музыке и не только. Сторона A — год в музыке, сторона B — другие тексты.',
        'position': 'Сторона {side} · трек {n} из {total}', 'draft_position': 'Черновик · пока не на пластинке',
        'draft': 'черновик', 'play': 'Включить видео', 'other_lang': 'Read in English',
        'liner': 'Вкладыш', 'liner_sub': 'о проекте',
        'side': 'Сторона', 'sides': {'A': 'год в музыке', 'B': 'другие тексты'}, 'record_side': 'Сторона пластинки',
        'read': 'Читать →', 'listen': 'Послушать целиком в Apple Music',
        'fragment_over': 'Это был фрагмент. Песня целиком и другие треки\u00a0— в посте.', 'close': 'Закрыть', 'min': 'мин', 'sound': 'Звук', 'stop': 'Остановить и поднять иглу',
        'note': 'Выберите название или опустите иглу на пластинку, чтобы послушать превью трека. '
                'Ширина дорожки зависит от времени чтения поста.',
        'toc': 'Содержание', 'intro': 'Вступление', 'h_link': 'Ссылка на этот раздел',
        'knob': {'auto': 'авто', 'light': 'светлая', 'dark': 'тёмная', 'autoLong': 'авто, как в системе',
                 'aria': 'Тема: {mode}. Нажмите, чтобы переключить.'},
        # cyber posts: the knob's fourth position, and the pills after the intro
        'cyber': {'knob': 'кибер',
                  'pills': 'Синяя или красная таблетка',
                  'blue': 'Синяя таблетка', 'blue_note': 'проснуться на обычном сайте',
                  'red': 'Красная таблетка', 'red_note': 'узнать, насколько глубока кроличья нора',
                  'city_url': 'https://expectfun.github.io/city/',
                  # a message on the City's HUD a few seconds after the reader arrives there, typed line by line (|)
                  'city_hint_head': 'Входящее · отправитель неизвестен',
                  'city_hint': 'Тук-тук.|Пост ждёт.|Следуй за белым кроликом.',
                  'taken': 'принята. Нажмите, чтобы выплюнуть и вернуться в кибер',
                  'stay': 'Или не берите никакую: листайте дальше и останетесь здесь.'},
    },
    'en': {
        'back': 'Back to the record', 'tracks_nav': 'Other tracks',
        'description': 'A collection of essays on music and more. Side A is a year in music; Side B is other writing.',
        'position': 'Side {side} · Track {n} of {total}', 'draft_position': 'Draft · not on the record yet',
        'draft': 'draft', 'play': 'Play video', 'other_lang': 'Читать по-русски',
        'liner': 'Liner notes', 'liner_sub': 'about the project',
        'side': 'Side', 'sides': {'A': 'year in music', 'B': 'other writing'}, 'record_side': 'Record side',
        'read': 'Read →', 'listen': 'Listen to the full song on Apple Music',
        'fragment_over': 'That was a fragment. The full song and more tracks are in the post.', 'close': 'Close', 'min': 'min', 'sound': 'Sound', 'stop': 'Stop and lift the needle',
        'note': "Pick a title or place the needle on the record to preview a track. "
                "Band width follows each post's reading time.",
        'toc': 'Contents', 'intro': 'Intro', 'h_link': 'Link to this section',
        'knob': {'auto': 'auto', 'light': 'light', 'dark': 'dark', 'autoLong': 'auto, follows the system',
                 'aria': 'Theme: {mode}. Click to change.'},
        'cyber': {'knob': 'cyber',
                  'pills': 'Blue pill or red pill',
                  'blue': 'Blue pill', 'blue_note': 'wake up on the ordinary site',
                  'red': 'Red pill', 'red_note': 'see how deep the rabbit hole goes',
                  'city_url': 'https://expectfun.github.io/city/',   # the City's English version is on its way
                  'city_hint_head': 'Incoming · sender unknown',
                  'city_hint': 'Knock, knock.|The post is waiting.|Follow the white rabbit.',
                  'taken': 'taken. Click to spit it out and go back to cyber',
                  'stay': 'Or take neither: keep scrolling and you stay right here.'},
    },
}


def read_post(path):
    s = open(path).read()
    fm, body = re.match(r'---\n(.*?)\n---\n(.*)', s, re.S).groups()
    meta = {}
    for line in fm.split('\n'):
        if ': ' in line and not line.startswith(' '):
            k, v = line.split(': ', 1)
            meta[k] = v.strip().strip('"')
    meta['slug'] = os.path.basename(path)[:-3]
    meta['draft'] = meta.get('draft') == 'true'
    meta['page'] = meta.get('page') == 'true'
    return meta, body


def load_posts():
    posts = {}
    for p in glob.glob(os.path.join(ROOT, 'posts', '*.md')):
        meta, body = read_post(p)
        assert meta['slug'] not in RESERVED, f'slug {meta["slug"]} clashes with a site folder'
        posts[meta['slug']] = (meta, body)
    return posts


def translations(slugs):
    pairs = {}
    for s in slugs:
        if s.endswith('-en') and s[:-3] in slugs:
            pairs[s] = s[:-3]
            pairs[s[:-3]] = s
    return pairs


def tracklist(posts, pairs):
    """The published tracks on each side, oldest first: their numbers never change."""
    metas = [m for m, _ in posts.values() if not m['draft'] and not m['page'] and not (m['slug'].endswith('-en') and m['slug'] in pairs)]
    by_date = lambda m: m.get('date', '')
    return {'A': sorted([m for m in metas if m['series'] == 'music'], key=by_date),
            'B': sorted([m for m in metas if m['series'] == 'other'], key=by_date)}


def anchor_id(text):
    """The id pandoc's gfm reader gives a heading with this text."""
    t = urllib.parse.unquote(text).strip().lower()
    t = re.sub(r'[^\w\- ]', '', t)
    return t.replace(' ', '-')


def vimeo_block(vid, lang):
    return (f'<div class="yt vimeo" data-vimeo="{vid}"><span>Vimeo</span>'
            f'<button type="button" aria-label="{UI[lang]["play"]}"></button></div>')


def youtube_block(vid, lang):
    return (f'<div class="yt" data-id="{vid}">'
            f'<img src="https://i.ytimg.com/vi/{vid}/hqdefault.jpg" alt="" loading="lazy">'
            f'<button type="button" aria-label="{UI[lang]["play"]}"></button></div>')


def split_cover(md, cover):
    """The cover is shown above the text: take it out of the body, keeping its caption and alt text for the header."""
    m = re.match(r'\s*!\[([^\]]*)\]\(' + re.escape(cover) + r'\)[ \t]*\n(?:\*(.+)\*[ \t]*\n)?', md)
    if not m:
        return md, '', ''
    return md[m.end():], m.group(2) or '', m.group(1)


def cover_alt_attrs(alt, caption):
    """The cover's alt text, also shown on hover (as its title) when there's no caption saying it already."""
    return f'alt="{html.escape(alt)}"' + (f' title="{html.escape(alt)}"' if alt and not caption else '')


def caption_html(cap):
    cap_html = subprocess.run(['pandoc', '-f', 'gfm', '-t', 'html'], input=cap,
                              capture_output=True, text=True, check=True).stdout.strip()
    return re.sub(r'^<p>|</p>$', '', cap_html)


def preprocess(md, lang):
    # image + italic caption line -> figure
    def fig(m):
        alt, src, cap = m.group(1), m.group(2), m.group(3)
        out = f'<figure><img src="{src}" alt="{html.escape(alt)}" loading="lazy">'
        if cap:
            out += f'<figcaption>{caption_html(cap)}</figcaption>'
        return out + '</figure>'
    md = re.sub(r'^!\[([^\]]*)\]\(([^)]+)\)[ \t]*(?:\n\*(.+)\*[ \t]*)?$', fig, md, flags=re.M)
    # bare YouTube URL on its own line -> click-to-load embed
    md = re.sub(r'^https://www\.youtube\.com/watch\?v=([\w-]{11})\S*[ \t]*$',
                lambda m: youtube_block(m.group(1), lang), md, flags=re.M)
    md = re.sub(r'^https://vimeo\.com/(\d+)\S*[ \t]*$', lambda m: vimeo_block(m.group(1), lang), md, flags=re.M)
    return md


def page_lang(meta, pairs):
    """A paired post's language comes from its name alone: slug-en is English, slug Russian (a Russian
    title can be all Latin, like «Alyona Alyona»). Only an unpaired post falls back to its title."""
    slug, t = meta['slug'], meta['title']
    if slug.endswith('-en') or slug in pairs:
        return 'en' if slug.endswith('-en') else 'ru'
    return 'en' if re.search(r'[A-Za-z]{3,}', t) and not re.search('[А-Яа-я]', t) else 'ru'


def in_lang(slug, lang, pairs):
    """The version of a track's post in the given language, if it has one."""
    return pairs[slug] if lang == 'en' and slug in pairs else slug


def lang_switch(here, links):
    """The language toggle: RU and EN on either side of a lever pointing at the current language.
    The whole thing is one link to the same place in the other language (styles in src/flip.html)."""
    there = 'en' if here == 'ru' else 'ru'
    label = UI[here]['other_lang']
    return (f'<a class="flip" data-lang="{here}" href="{links[there]}" hreflang="{there}" '
            f'title="{label}" aria-label="{label}">'
            '<span class="flip-l" lang="ru">RU</span>'
            '<svg viewBox="0 0 24 26" aria-hidden="true">'
            '<rect x="2.5" y="14" width="19" height="10" rx="2.5" fill="#141210" stroke="currentColor" stroke-opacity=".6"/>'
            '<g class="lever"><path d="M 12,18 V 5.5" stroke="currentColor" stroke-opacity=".85" stroke-width="2.4" stroke-linecap="round"/>'
            '<circle cx="12" cy="4.6" r="1.1" fill="var(--accent)"/></g>'
            '<circle cx="12" cy="18" r="3.3" fill="#24201c" stroke="#fff" stroke-opacity=".18" stroke-width=".6"/>'
            '</svg><span class="flip-l" lang="en">EN</span></a>')


def alternates(urls):
    """hreflang links, so search engines can offer each reader their language."""
    return ''.join(f'\n<link rel="alternate" hreflang="{code}" href="{SITE}{path}">' for code, path in urls.items())


def first_paragraph(body):
    """Plain text of the first paragraph, as a fallback description for pages without a teaser."""
    for block in re.split(r'\n\s*\n', body.strip()):
        text = block.strip()
        if not text or text.startswith(('#', '!', '---', '```')):
            continue
        text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)
        text = re.sub(r'[*_`]+', '', text)
        return re.sub(r'\s+', ' ', text)
    return ''


def social_meta(title, desc, url, image, lang, og_type='website', published='', has_alt=False, image_size=None):
    """Canonical URL, description, Open Graph and Twitter Card tags for link previews."""
    e = lambda s: html.escape(s, quote=True)
    locale, alt_locale = ('ru_RU', 'en_US') if lang == 'ru' else ('en_US', 'ru_RU')
    tags = [
        f'<link rel="canonical" href="{e(url)}">',
        f'<meta name="description" content="{e(desc)}">',
        f'<meta property="og:type" content="{og_type}">',
        '<meta property="og:site_name" content="Longplay">',
        f'<meta property="og:title" content="{e(title)}">',
        f'<meta property="og:description" content="{e(desc)}">',
        f'<meta property="og:url" content="{e(url)}">',
        f'<meta property="og:locale" content="{locale}">',
    ]
    if has_alt:
        tags.append(f'<meta property="og:locale:alternate" content="{alt_locale}">')
    tags.append(f'<meta property="og:image" content="{e(image)}">')
    if image_size:
        tags.append(f'<meta property="og:image:width" content="{image_size[0]}">')
        tags.append(f'<meta property="og:image:height" content="{image_size[1]}">')
    if og_type == 'article' and published:
        tags.append(f'<meta property="article:published_time" content="{e(published)}">')
    tags.extend([
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{e(title)}">',
        f'<meta name="twitter:description" content="{e(desc)}">',
        f'<meta name="twitter:image" content="{e(image)}">',
    ])
    return '\n' + '\n'.join(tags)


def knob_text(lang, cyber=False):
    """The knob's position names; a cyber post's knob has a fourth, cyber."""
    text = {**UI[lang]['knob'], **({'cyber': UI[lang]['cyber']['knob']} if cyber else {})}
    return html.escape(json.dumps(text, ensure_ascii=False))


def cyber_parts(meta, lang):
    """theme: cyber in the front matter: the pills (where the post has a {{pills}} line, after its intro)
    and the cyber looks, all from src/cyber.html, whose parts go to {{cyber_head}} and so on."""
    names = ('head', 'pills', 'script')
    if meta.get('theme') != 'cyber':
        return {f'cyber_{n}': '' for n in names}
    t = UI[lang]['cyber']
    text = {**{f't_{k}': html.escape(v) for k, v in t.items()},
            # rain: messages hidden in overdrive's digital rain, separated by |
            'cyber_rain': html.escape(meta.get('rain', '')),
            # city: where the post waits in the City, so the white rabbit leads there (booth by default, or terminal)
            'cyber_city_to': html.escape(meta.get('city', 'booth'))}
    return {f'cyber_{n}': fill(PARTS['cyber'][n], text) for n in names}


def contents(meta, body_html, lang):
    """toc: true in the front matter: where the post has a {{toc}} line, a Contents section listing the intro
    (back to the top of the page) and the post's sections (## headings) by their full titles; with it each
    section heading gets a # to link to it."""
    if meta.get('toc') != 'true':
        return body_html.replace('<p>{{toc}}</p>', '')
    ui = UI[lang]
    heads = [('top', html.escape(ui['intro']))] + \
            [(hid, re.sub(r'<[^>]+>', '', title).strip())
             for hid, title in re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', body_html, re.S)]
    items = ''.join(f'<li><a href="#{hid}">{title}</a></li>' for hid, title in heads)
    toc = f'<nav class="toc" aria-label="{ui["toc"]}"><h2>{ui["toc"]}</h2>\n<ol>{items}</ol></nav>'
    body_html = re.sub(r'<h2 id="([^"]+)">(.*?)</h2>',
                       lambda m: f'<h2 id="{m.group(1)}">{m.group(2)}'
                                 f'<a class="h-link" href="#{m.group(1)}" aria-label="{ui["h_link"]}">#</a></h2>',
                       body_html, flags=re.S)
    return body_html.replace('<p>{{toc}}</p>', toc)


def fill(template, values):
    for k, v in values.items():
        template = template.replace('{{' + k + '}}', v)
    return template


def notice(meta, pairs):
    """The line under a translation's title. translated_from: en marks a Russian translation of an
    English original, and stays after review, linking to the original; translation: machine adds
    that nobody has reviewed it yet, and sensitive: true makes that a fuller warning. A note: in the
    front matter (Markdown) follows as a line of its own, e.g. where a post was first published."""
    note = f'\n    <p class="notice">{caption_html(meta["note"])}</p>' if meta.get('note') else ''
    machine = meta.get('translation') == 'machine'
    if meta.get('translated_from') == 'en' and meta['slug'] in pairs:
        link = f'<a href="../{pairs[meta["slug"]]}/" lang="en" hreflang="en">читать оригинал</a>'
        text = (f'Машинный перевод с английского, автор его ещё не вычитал. Оригинал написан на английском: {link}.'
                if machine else f'Перевод с английского. Оригинал написан на английском: {link}.')
    elif machine and meta.get('sensitive') == 'true':
        text = ('Machine-translated, not yet reviewed by the author. The subject is painful and sensitive, '
                'and in translation some wording may have come out harsher or less precise than in the '
                'Russian original. Please read with that in mind.')
    elif machine:
        text = 'Machine-translated, not yet reviewed by the author.'
    else:
        return note.lstrip()
    return f'<p class="notice">{text}</p>' + note


def build_post(meta, body, sides, pairs, posts):
    slug = meta['slug']
    lang = page_lang(meta, pairs)
    ui = UI[lang]
    record = '../en/' if lang == 'en' else '../'
    track_slug = pairs[slug] if slug.endswith('-en') and slug in pairs else slug
    side, idx = next(((s, i) for s in 'AB' for i, m in enumerate(sides[s]) if m['slug'] == track_slug),
                     ('B' if meta.get('series') == 'other' else 'A', None))
    tracks = sides[side]

    body, cover_caption, cover_alt = split_cover(body, meta['cover']) if 'cover' in meta else (body, '', '')
    # gfm+attributes: a heading can set its own short anchor, ## Вариант 1: саундтреки {#option-1}
    body_html = subprocess.run(['pandoc', '-f', 'gfm+attributes', '-t', 'html', '--wrap=none'],
                               input=preprocess(body, lang),
                               capture_output=True, text=True, check=True).stdout
    # in-page links were written for Obsidian (#Heading%20text); point them at pandoc's heading ids
    body_html = re.sub(r'href="#([^"]+)"', lambda m: f'href="#{anchor_id(m.group(1))}"', body_html)
    cyber = cyber_parts(meta, lang)
    body_html = body_html.replace('<p>{{pills}}</p>', cyber['cyber_pills'])
    body_html = contents(meta, body_html, lang)

    # previous and next stay in this page's language
    def nav(j, rel):
        if idx is None or not 0 <= j < len(tracks):
            return '<span></span>'
        t = posts[in_lang(tracks[j]['slug'], lang, pairs)][0]
        label = f'{side}{j + 1} · {html.escape(t["title"])}'
        text = f'← {label}' if rel == 'prev' else f'{label} →'
        return f'<a class="{rel}" href="../{t["slug"]}/">{text}</a>'

    alt_link, alt_urls = '', {lang: f'{slug}/'}
    if slug in pairs:
        other = pairs[slug]
        alt_link = lang_switch(lang, {'ru': f'../{other}/', 'en': f'../{other}/'})
        alt_urls['en' if lang == 'ru' else 'ru'] = f'{other}/'
    page_url = f'{SITE}{slug}/'
    og_default = f'{SITE}images/og-{lang}.png'
    og_image = urllib.parse.urljoin(page_url, meta['cover']) if 'cover' in meta else og_default
    og_desc = meta.get('teaser') or first_paragraph(body) or ui['description']
    page = fill(TEMPLATES['post'], {
        'lang': lang,
        'meta': social_meta(
            meta['title'], og_desc, page_url, og_image, lang,
            og_type='website' if meta['page'] else 'article',
            published='' if meta['draft'] or meta['page'] else meta.get('date', ''),
            has_alt=len(alt_urls) > 1,
            image_size=None if 'cover' in meta else (1200, 630),
        ),
        'alternates': alternates(alt_urls) if len(alt_urls) > 1 else '',
        't_back': ui['back'],
        'knob_text': knob_text(lang, meta.get('theme') == 'cyber'),
        **cyber,
        'side': side,
        'body_class': 'draft' if meta['draft'] else '',
        'robots': '\n<meta name="robots" content="noindex">' if meta['draft'] else '',
        'title': html.escape(meta['title']),
        'hero': '' if 'cover' not in meta else
                f'  <figure class="hero"><img src="{meta["cover"]}" {cover_alt_attrs(cover_alt, cover_caption)}>'
                + (f'<figcaption>{caption_html(cover_caption)}</figcaption>' if cover_caption else '') + '</figure>\n',
        # a page's subtitle sits where a post has its year: «Вкладыш» over «о проекте»
        'year': (ui['liner_sub'] if meta['page'] else ui['draft'] if meta['draft'] else meta.get('date', '')[:4]),
        'notice': notice(meta, pairs),
        'tracks': '' if meta['page'] else
                  f'  <nav class="tracks" aria-label="{ui["tracks_nav"]}">\n'
                  f'    {nav(idx - 1 if idx is not None else -1, "prev")}\n'
                  f'    <span class="pos">{ui["draft_position"] if idx is None else ui["position"].format(side=side, n=idx + 1, total=len(tracks))}</span>\n'
                  f'    {nav(idx + 1 if idx is not None else -1, "next")}\n'
                  '  </nav>\n',
        'alt_link': alt_link,
        'back': record if idx is None else f'{record}#{side}{idx + 1}',
        'body': body_html,
    })
    os.makedirs(os.path.join(ROOT, slug), exist_ok=True)
    open(os.path.join(ROOT, slug, 'index.html'), 'w').write(page)


def load_previews():
    """src/previews.json: for each track, the Apple Music song whose official 30-second preview plays under the
    needle on the record (its iTunes id, and the storefront if it isn't in the US one). The preview's address,
    the song's Apple Music page and its name are looked up once and kept in the same file; delete an entry's
    url to look it up again (Apple's preview addresses can change). An entry's label, if set, is the name shown on the
    card instead of Apple's (whose artist is sometimes a whole cast, or in a script that runs the other way)."""
    path = os.path.join(SRC, 'previews.json')
    if not os.path.exists(path):
        return {}
    previews = json.load(open(path))
    changed = False
    for slug, p in previews.items():
        if p.get('url'):
            continue
        q = urllib.parse.urlencode({'id': p['id'], 'country': p.get('country', 'us')})
        r = json.load(urllib.request.urlopen(f'https://itunes.apple.com/lookup?{q}', timeout=20))['results'][0]
        p.update(url=r['previewUrl'], link=r['trackViewUrl'].split('?')[0], song=f'{r["artistName"]} — {r["trackName"]}')
        changed = True
    if changed:
        open(path, 'w').write(json.dumps(previews, ensure_ascii=False, indent=2) + '\n')
    return previews


def build_index(posts, sides, pairs, lang, previews):
    """The record in one language: Russian at the root, English at en/, one level down."""
    ui, root = UI[lang], '../' if lang == 'en' else ''
    def track(m):
        meta, body = posts[in_lang(m['slug'], lang, pairs)]
        words = len(re.findall(r'\w+', re.sub(r'\(([^)]*)\)|https?://\S+', '', body)))
        return {'slug': meta['slug'], 'title': meta['title'], 'year': m['date'][:4],
                'min': max(1, round(words / WORDS_PER_MIN)),
                'cover': meta['cover'].replace('../images/', ''), 'page': f'{root}{meta["slug"]}/',
                'teaser': meta.get('teaser', m['teaser']),
                **({'preview': {'url': previews[m['slug']]['url'], 'link': previews[m['slug']]['link'],
                                'song': previews[m['slug']].get('label') or previews[m['slug']]['song']}}
                   if m['slug'] in previews else {})}
    data = {s: {'name': ui['sides'][s], 'tracks': [track(m) for m in sides[s]]} for s in 'AB'}
    page = fill(TEMPLATES['index'], {
        'sides': json.dumps(data, ensure_ascii=False, indent=1),
        'lang': lang, 'root': root,
        'meta': social_meta(
            'Longplay', ui['description'], f'{SITE}en/' if lang == 'en' else SITE,
            f'{SITE}images/og-{lang}.png', lang,
            has_alt=True, image_size=(1200, 630),
        ),
        'alternates': alternates({'ru': '', 'en': 'en/'}),
        'lang_switch': lang_switch(lang, {'ru': '../', 'en': 'en/'}),
        'knob_text': knob_text(lang),
        **{f't_{k}': ui[k] for k in ('side', 'record_side', 'read', 'close', 'min', 'sound', 'stop', 'note', 'listen', 'fragment_over')},
        't_side_a': ui['sides']['A'], 't_side_b': ui['sides']['B'],
        't_liner': ui['liner'], 't_liner_sub': ui['liner_sub'],
        'liner_href': f'{root}about-en/' if lang == 'en' else 'about/',
    })
    out = os.path.join(ROOT, 'en') if lang == 'en' else ROOT
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, 'index.html'), 'w').write(page)


# the theme knob and the language toggle's styles and script, shared by both pages
PARTS = {name: open(os.path.join(SRC, name + '.html')).read() for name in ('knob', 'flip')}
PARTS['cyber'] = dict(re.findall(r'<!-- part: (\w+) -->\n(.*?)(?=<!-- part: |\Z)',
                                 open(os.path.join(SRC, 'cyber.html')).read(), re.S))
TEMPLATES = {name: open(os.path.join(SRC, name + '.html')).read()
             .replace('{{knob}}', PARTS['knob']).replace('{{flip}}', PARTS['flip'])
             for name in ('index', 'post')}

if __name__ == '__main__':
    posts = load_posts()
    pairs = translations(posts.keys())
    sides = tracklist(posts, pairs)
    # pages of posts that were renamed or removed linger until deleted by hand
    for d in glob.glob(os.path.join(ROOT, '*', 'index.html')):
        name = os.path.basename(os.path.dirname(d))
        if name not in posts and name not in RESERVED:
            print(f'note: {name}/ has no post in posts/ any more')
    for meta, body in posts.values():
        build_post(meta, body, sides, pairs, posts)
    previews = load_previews()
    build_index(posts, sides, pairs, 'ru', previews)
    build_index(posts, sides, pairs, 'en', previews)
    print(f'built the record (ru, en) + {len(posts)} posts:',
          ', '.join(s + (' (draft)' if m['draft'] else ' (page)' if m['page'] else '') for s, (m, _) in sorted(posts.items())))
