#!/usr/bin/env python3
"""Public-site visibility and conversion regression checks. Standard library only."""
import base64, hashlib, json, re, xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parents[2]
class Scan(HTMLParser):
    def __init__(self,text):
        super().__init__(convert_charrefs=True)
        self.links=[];self.assets=[];self.scripts=[];self.forms=[];self.metas={};self.jsonld=[];self.ld=False;self.buf=[];self.h1=0
        self.feed(text)
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='a':self.links.append(a)
        if tag=='script' and a.get('src'):self.assets.append(a['src'])
        if tag=='meta':self.metas[a.get('name',a.get('property',''))]=a.get('content','')
        if tag=='script':self.scripts.append(a)
        if tag=='form':self.forms.append(a)
        if tag=='h1':self.h1+=1
        if tag=='script' and a.get('type')=='application/ld+json':self.ld=True;self.buf=[]
    def handle_data(self,data):
        if self.ld:self.buf.append(data)
    def handle_endtag(self,tag):
        if tag=='script' and self.ld:self.jsonld.append(json.loads(''.join(self.buf)));self.ld=False

def objects(x):
    if isinstance(x,dict):
        yield x
        for v in x.values():yield from objects(v)
    elif isinstance(x,list):
        for v in x:yield from objects(v)

def check_legacy():
    ns={'s':'http://www.sitemaps.org/schemas/sitemap/0.9'}
    urls=[n.text for n in ET.parse(ROOT/'sitemap.xml').findall('s:url/s:loc',ns)]
    checked=0;ignored=0;bookings=0
    for url in urls:
        path=ROOT/urlsplit(url).path.lstrip('/')/'index.html'
        if not path.exists():continue
        text=path.read_text();s=Scan(text)
        if 'kansei-ga4' not in s.metas:continue
        checked+=1
        assert sum(src.partition('?')[0] == '/assets/analytics.20261101.js' for src in s.assets)==1, f'Incorrect analytics inclusion: {path}'
        assert not any('analytics.20261009' in a for a in s.assets), f'Old analytics active: {path}'
        assert s.metas['kansei-ga4']=='G-F1EVW66L9S'
        assert s.h1==1, f'Expected one H1: {path}'
        assert 'max-image-preview:large' in s.metas.get('robots',''), f'Missing preview permission: {path}'
        if 'menu-secondary' in text:
            assert any(a.get('href')=='/ultraljud/bilder/' for a in s.links), f'Missing HTML image-library link: {path}'
        for a in s.links:
            u=urlsplit(a.get('href',''))
            if u.hostname in ['www.bokadirekt.se','bokadirekt.se'] and '48847' in u.path:
                assert a.get('data-measure') in ['booking_click','ignore'], f'Unclassified clinic link: {path}'
                if a['data-measure']=='ignore':ignored+=1
                else:bookings+=1
    assert checked>=120,checked
    check_clinic_content()
    nap=(ROOT/'naprapati/index.html').read_text()
    assert 'Specialistmedverkan sker efter förfrågan' in nap
    assert '590' in (ROOT/'priser/index.html').read_text(), 'Written report price missing'
    cookie=(ROOT/'cookie/index.html').read_text()
    assert 'statistik-kallgrupp' in cookie and 'sessionStorage' in cookie
    assert ignored>0 and bookings>0
    print(f'PASS: {checked} indexable clinic pages use one consent bridge; {bookings} booking links and {ignored} non-booking links explicitly separated.')
    print('PASS: shared HTML discovery, one H1, large-image permission, current offers, clinic representation and measurement disclosure.')
    print('Scope: these are site regressions, not measured rankings, AI citations or confirmed bookings.')

def check_clinic_content():
    # Only current published offer schemas are compared; unrelated campaign prices are not touched.
    hy=Scan((ROOT/'hyaluronsyra/index.html').read_text())
    offers=[x for b in hy.jsonld for x in objects(b) if x.get('@type')=='Offer' and str(x.get('price')) in ['2490','4980','2990','5980']]
    assert {'2490','4980','2990','5980'}<={str(x['price']) for x in offers}, 'Hyaluron one/two-joint prices diverge'
    for rel in ['index.html','hyaluronsyra/index.html','priser/index.html','injektioner/index.html']:
        text=(ROOT/rel).read_text()
        assert not re.search(r'(?<!\d)(?:3[ \u00a0]?190|5[ \u00a0]?790|6[ \u00a0]?290)\s*(?:kr|SEK)',text), 'Old hyaluron offer on '+rel
    nap=(ROOT/'naprapati/index.html').read_text()
    assert 'vi arbetar sida vid sida med leg. fysioterapeut' not in nap
    article=(ROOT/'blogg/naprapat-fysioterapeut-kiropraktor-eller-ortoped/index.html').read_text()
    assert 'alla leder till samma bedömning' not in article
    assert 'Specialistmedverkan planeras separat efter förfrågan' in article
    assert 'under samma tak' not in article

def check_simplybook():
    """The clinic now uses local pages with a separately isolated SimplyBook checkout."""
    ns = {'s':'http://www.sitemaps.org/schemas/sitemap/0.9'}
    urls = [n.text for n in ET.parse(ROOT/'sitemap.xml').findall('s:url/s:loc', ns)]
    assert len(set(urls)) >= 230, 'Unexpected drop in indexed clinic pages'
    blocked = ('bokadirekt.se','supabase.co','api.resend.com','googletagmanager',
               'google-analytics.com','gtag(','chrome-extension://','/assets/analytics.')
    common_script = None
    booking_links = 0
    for url in urls:
        route = urlsplit(url).path
        path = ROOT/route.lstrip('/')/'index.html'
        text = path.read_text()
        page = Scan(text)
        assert page.h1 == 1, f'Expected one H1: {route}'
        assert 'max-image-preview:large' in page.metas.get('robots',''), route
        assert page.metas.get('referrer') == 'no-referrer', route
        lower = text.lower()
        assert 'kansei-ga4' not in page.metas and not any(x in lower for x in blocked), route
        assert "connect-src 'self'" in text and "frame-src 'self'" in text, route
        assert not any(form.get('action') for form in page.forms), route
        scripts = [a for a in page.scripts if a.get('type') != 'application/ld+json']
        assert len(scripts) == 1 and scripts[0].get('id') == 'kansei-local', route
        asset = scripts[0].get('src','')
        assert re.fullmatch('/kansei-media/[a-f0-9]{64}\\.js', asset), route
        if common_script is None:
            common_script = asset
            data = (ROOT/asset[1:]).read_bytes()
            digest = hashlib.sha256(data)
            assert Path(asset).stem == digest.hexdigest(), asset
            expected = 'sha256-' + base64.b64encode(digest.digest()).decode()
            code = data.decode()
            assert '/bookings/simplybook/' in code and not any(x in code.lower() for x in blocked)
        assert asset == common_script and scripts[0].get('integrity') == expected, route
        hrefs = {link.get('href','') for link in page.links}
        assert {'/bookings/', '/kontakt/', '/kliniken/dina-personuppgifter/'} <= hrefs, route
        for href in hrefs:
            link = urlsplit(href)
            if link.path == '/bookings/':
                assert not link.netloc and (not link.query or re.fullmatch(r'val=\d+', link.query)), href
                booking_links += 1
            if 'simplybook.' in (link.hostname or ''):
                assert link.scheme == 'https' and link.netloc == 'kansei.simplybook.it' and not link.query, href

    booking = (ROOT/'bookings/index.html').read_text()
    tiles = re.findall(r'class="kb-tile" data-type="[^"]+" data-id="([^"]+)"', booking)
    assert len(tiles) == len(set(tiles)) >= 37 and {'prp','hyaluron-axel','hyaluron-hoft','hyaluron-kna'} <= set(tiles)
    frame = (ROOT/'bookings/simplybook/index.html').read_text()
    widget = Scan(frame)
    assert 'noindex' in widget.metas['robots'] and widget.metas['referrer'] == 'no-referrer'
    assert widget.assets == ['https://widget.simplybook.it/v2/widget/widget.js']
    assert 'frame-src https://kansei.simplybook.it;' in frame and 'payment https://kansei.simplybook.it' in frame
    ids = json.loads(re.search(r'const valid=(\[[\d, ]+\])', frame)[1])
    assert len(ids) == len(set(ids)) == len(tiles) and 49 not in ids, 'Unexpected public service list'
    assert 'https://kansei.simplybook.it/v2/client/sign-in/' in (ROOT/'mina-bokningar/index.html').read_text()
    assert 'https://kansei.simplybook.it/v2/contact-widget/' in (ROOT/'kontakt/index.html').read_text()
    privacy = (ROOT/'kliniken/dina-personuppgifter/index.html').read_text()
    assert 'SimplyBook' in privacy and 'Skicka inte hälsouppgifter' in privacy
    assert '/kliniken/dina-personuppgifter/' in (ROOT/'cookie/index.html').read_text()
    check_clinic_content()
    assert 'legitimerad naprapat' in (ROOT/'naprapati/index.html').read_text().lower()
    assert 'skriftligt utlåtande' in (ROOT/'priser/index.html').read_text().lower()
    hy = (ROOT/'hyaluronsyra/index.html').read_text()
    offers = [o for block in Scan(hy).jsonld for o in objects(block) if o.get('@type')=='Offer']
    assert len(offers) == 4 and all(o['priceCurrency']=='SEK' for o in offers)
    body = re.sub(r'\s+', '', hy.split('<main',1)[1].split('</main>',1)[0])
    assert all(str(o['price'])+'kr' in body for o in offers), 'Schema and public prices diverge'
    print(f'PASS: {len(urls)} clinic pages, {booking_links} booking links and {len(tiles)} services.')
    print('PASS: shared local script, no legacy trackers, isolated SimplyBook checkout, price and privacy checks.')

if __name__=='__main__':
    if (ROOT/'bookings/simplybook/index.html').exists():
        check_simplybook()
    else:
        check_legacy()
