// ABOUTME: The reading view: renders the route's page (title, tagline, as of, numbers, body, references, mentioned by) or the derived index (title, tagline, as of), and the top line's crumb (kind :: title), then scrolls to the route's heading (opening the folds around it) or back to where the reader was.
// ABOUTME: Its body's headings fold: each heading and what lies under it is a section.fold whose .fold-body hides (hidden="until-found", so find-in-page still reveals it); every render starts unfolded. Printing opens every fold, note and Mentioned by, and closes them again after.
// ABOUTME: Entry point: VIEWER.page.mount(reader, article, crumb) once; it follows the frame's 'route' event; VIEWER.page.landing (the heading a jump is still on its way to), .isFolded(heading), .toggleFold(heading), .foldAll(heading), .unfoldAll(heading) for the keys.
(function () {
  'use strict';
  const VIEWER = window.VIEWER;
  const model = VIEWER.model;
  const frame = VIEWER.frame;
  const markdown = VIEWER.markdown;
  const el = frame.el;
  // The heading a jump is still on its way to (the figures above it decoding), or null.
  const page = (VIEWER.page = { landing: null });

  let reader = null;
  let article = null;
  let crumb = null;
  let shownPageId; // undefined before the first render; null is the index
  let renderCount = 0;

  const kindDot = (kindId) => el('span', { class: 'kind-dot', style: { '--kind': model.kindColour(kindId) }, 'aria-hidden': 'true' });
  const mathSpan = (attrs, text) => el('span', Object.assign({ html: markdown.mathHtml(text) }, attrs));

  // ==== the index ====

  function indexView() {
    const sections = model.kinds.map((kind) => {
      const members = model.pages.filter((member) => member.kind === kind.id);
      if (!members.length) return null;
      return el('section', { class: 'index-kind' }, [
        el('h2', null, [kindDot(kind.id), kind.label, el('span', { class: 'count', text: String(members.length) })]),
        el('ul', { class: 'index-list' }, members.map((member) => el('li', { class: (kind.pinned || []).includes(member.id) ? 'pinned' : null }, el('a', { href: frame.href({ page: member.id }) }, [
          mathSpan({ class: 'index-title' }, member.title),
          mathSpan({ class: 'index-tagline' }, model.unlinked(member.tagline)),
          member.as_of ? el('span', { class: 'index-as-of', text: 'as of ' + member.as_of }) : null
        ]))))
      ]);
    });
    const count = model.pages.length;
    return [
      el('header', { class: 'page-head' }, [
        el('h1', { text: model.meta.title || 'Deck' }),
        el('p', { class: 'tagline', text: count + ' page' + (count === 1 ? '' : 's') + '. Press / to jump to a page, fs to a heading.' })
      ]),
      el('div', { class: 'index' }, sections)
    ];
  }

  // ==== a page ====

  function numberTiles(shown) {
    if (!shown.numbers.length) return null;
    return el('div', { class: 'numbers' }, shown.numbers.map((number) => {
      const source = model.sourceById[number.source] || { id: number.source, label: number.source, blurb: '' };
      const ref = number.ref ? model.refById[number.ref] : null;
      const holder = number.page ? model.page(number.page) : null;
      return el('div', { class: 'number source-' + source.id, title: source.blurb }, [
        el('span', { class: 'number-badge', text: source.label }),
        el('div', { class: 'number-value' }, [mathSpan({}, number.value), number.unit ? ' ' : null, number.unit ? mathSpan({ class: 'number-unit' }, number.unit) : null]),
        number.label ? mathSpan({ class: 'number-label' }, number.label) : null,
        ref ? el('button', { type: 'button', class: 'cite', 'data-ref': ref.id, text: model.citeLabel(ref) }) : null,
        holder ? el('a', { class: 'page-link', href: frame.href({ page: holder.id }), html: '→ ' + markdown.mathHtml(holder.title) }) : null
      ]);
    }));
  }

  const sentence = (text) => (/[.?!]$/.test(text) ? text : text + '.');

  function referenceList(shown) {
    if (!shown.refs.length) return null;
    return el('section', { class: 'references' }, [
      el('h2', { text: 'References' }),
      el('ol', null, shown.refs.map((refId) => {
        const ref = model.refById[refId] || { id: refId, label: refId, title: '', authors: '' };
        return el('li', { 'data-ref': ref.id }, [
          el('span', { class: 'ref-label', text: model.citeLabel(ref) }),
          ref.authors ? el('span', { class: 'ref-authors', text: sentence(ref.authors) }) : null,
          ref.title ? el('cite', { text: sentence(ref.title) }) : null,
          ref.venue ? el('span', { class: 'ref-venue', text: sentence(ref.venue) }) : null,
          ref.url ? el('a', { href: ref.url, target: '_blank', rel: 'noopener', text: ref.doi ? 'doi:' + ref.doi : ref.arxiv ? 'arXiv:' + ref.arxiv : 'link' }) : null
        ]);
      }))
    ]);
  }

  // A fold, closed on every render (its open state is neither kept nor in the URL); with no
  // page mentioning this one, no fold, only the note.
  function mentionedBySection(shown) {
    const sources = model.mentionedBy(shown.id).map(model.page).filter(Boolean);
    if (!sources.length) {
      return el('section', { class: 'mentioned-by' }, [
        el('h2', { text: 'Mentioned by' }),
        el('p', { class: 'none', text: 'No page mentions this one yet.' })
      ]);
    }
    return el('section', { class: 'mentioned-by' }, el('details', null, [
      el('summary', null, el('h2', { text: 'Mentioned by (' + sources.length + ')' })),
      el('ul', null, sources.map((source) => el('li', null, [
        el('a', { class: 'page-link', href: frame.href({ page: source.id }), style: { '--kind': model.kindColour(source.kind) }, html: markdown.mathHtml(source.title) }),
        mathSpan({ class: 'mention-tagline' }, model.unlinked(source.tagline))
      ])))
    ]));
  }

  // The body as read: the slides top to bottom, each after the first under a quiet rule that names
  // its number (data-slide), then, under a "Reference" divider, the reference part. A page with no
  // slides is its reference part alone, with no divider. The page the deck starts on shows the
  // deck's diagrams first, one band each, top to bottom, as its first slide (a click opens a block's
  // page).
  function pageBody(shown) {
    const diagrams = VIEWER.deck.root && VIEWER.deck.root.page === shown.id ? deckDiagrams() : [];
    const parts = shown.slides.map((slideSource, index) =>
      (index || diagrams.length ? '<hr class="slide-break" data-slide="' + (index + 1) + '">' : '') + markdown.render(slideSource, shown));
    if ((shown.slides.length || diagrams.length) && shown.reference) parts.push('<div class="reference-break" role="separator">Reference</div>');
    parts.push(markdown.render(shown.reference, shown));
    const body = el('div', { class: 'page-body', html: parts.join('') });
    body.prepend(...diagrams);
    return body;
  }

  // Every diagram of the deck, the top one first, then each block's that draws one, depth first.
  function deckDiagrams() {
    const diagrams = [];
    // A click opens the block's page; a block with no page shows its diagram, the band below; with neither, the
    // page of its first block.
    const onPick = (block) => {
      if (VIEWER.deck.isPlaceholder(block)) return;
      const band = block.page ? null : article.querySelector('.deck-band[data-block="' + CSS.escape(block.id) + '"]');
      if (band) band.scrollIntoView({ block: 'start', behavior: 'smooth' });
      else {
        const first = VIEWER.deck.firstStop(block);
        const target = block.page || (first && VIEWER.deck.nodeOf(first.page).page);
        if (target) frame.go({ page: target });
      }
    };
    const add = (node) => {
      if (node.diagram) {
        diagrams.push(el('div', { class: 'deck-band', 'data-block': node.id }, [el('p', { class: 'deck-band-title', text: VIEWER.deck.diagramTitle(node) }),
          VIEWER.deck.diagram(node, { onPick: onPick })]));
      }
      node.blocks.forEach(add);
    };
    add(VIEWER.deck.root);
    return diagrams;
  }

  function pageView(shown) {
    return [
      el('header', { class: 'page-head' }, [
        el('h1', { html: markdown.mathHtml(shown.title) }),
        el('p', { class: 'tagline', html: markdown.inline(shown.tagline, shown) }),
        shown.as_of ? el('p', { class: 'as-of', text: 'as of ' + shown.as_of }) : null,
        numberTiles(shown)
      ]),
      foldSections(pageBody(shown)),
      referenceList(shown),
      mentionedBySection(shown),
      el('footer', { class: 'page-source', text: shown.source })
    ];
  }

  // ==== folds ====

  // One pass over the body: a heading and everything up to the next heading of its level or
  // higher becomes section.fold (the heading, then a .fold-body holding the rest, deeper sections
  // nested in it). A heading with nothing under it gets no .fold-body, so it never folds. Whether
  // a section is folded is one fact, its .fold-body's `hidden`; page.css draws the marker from it,
  // and find-in-page, which removes `hidden="until-found"` itself, opens a fold with no help.
  // A slide's rule and the Reference divider close every section: no fold reaches past them.
  // Every child is moved to the end in turn, so the body keeps its order.
  function foldSections(pageBody) {
    const openSections = []; // { headingLevel, foldBody }, outermost first
    for (const child of Array.from(pageBody.children)) {
      const headingLevel = /^H[1-6]$/.test(child.tagName) && child.dataset.slug !== undefined ? Number(child.tagName[1]) : 0;
      if (child.matches('.slide-break, .reference-break')) openSections.length = 0;
      const innermost = openSections[openSections.length - 1];
      if (!headingLevel) {
        (innermost ? innermost.foldBody : pageBody).appendChild(child);
        continue;
      }
      while (openSections.length && openSections[openSections.length - 1].headingLevel >= headingLevel) openSections.pop();
      const parent = openSections.length ? openSections[openSections.length - 1].foldBody : pageBody;
      const foldBody = el('div', { class: 'fold-body' });
      parent.appendChild(el('section', { class: 'fold' }, [child, foldBody]));
      openSections.push({ headingLevel: headingLevel, foldBody: foldBody });
    }
    pageBody.querySelectorAll('.fold-body:empty').forEach((foldBody) => foldBody.remove());
    return pageBody;
  }

  const foldBodyOf = (heading) => heading.parentElement.querySelector(':scope > .fold-body');
  const isFolded = (heading) => {
    const foldBody = foldBodyOf(heading);
    return !!foldBody && foldBody.hasAttribute('hidden');
  };

  function setFolded(heading, folded) {
    const foldBody = foldBodyOf(heading);
    if (!foldBody) return;
    if (folded) foldBody.setAttribute('hidden', 'until-found');
    else foldBody.removeAttribute('hidden');
  }

  // Every fold around a heading opens, so a jump to it can land.
  function reveal(heading) {
    for (let hidden = heading.closest('[hidden]'); hidden; hidden = heading.closest('[hidden]')) hidden.removeAttribute('hidden');
  }

  // The heading that shows for `heading`: itself, or the heading of the outermost folded section
  // hiding it.
  function shownHeading(heading) {
    let section = heading.parentElement;
    while (section.parentElement.closest('[hidden]')) section = section.parentElement.closest('.fold');
    return section.firstElementChild;
  }

  const offsetInReader = (element) => element.getBoundingClientRect().top - reader.getBoundingClientRect().top;

  // Changes the folds keeping the reader's place: `heading` (the one at the reader's top, or null)
  // stays where it was; when its content folds away, it (or the heading now showing for it) comes
  // down to the top if it was above it.
  function keepingPlace(heading, change) {
    if (!heading) {
      change();
      return;
    }
    const before = offsetInReader(heading);
    change();
    const shown = shownHeading(heading);
    const wanted = shown !== heading || isFolded(heading) ? Math.max(0, before) : before;
    reader.scrollTop += offsetInReader(shown) - wanted;
  }

  const bodyHeadings = () => Array.from(article.querySelectorAll('.page-body .fold > [data-slug]'));

  // ==== slides in reading mode ====

  // The slide at the reading line (a quarter down the reader), or null: a page with no slides, or the
  // reader in its reference part.
  page.slideAtReadingLine = function () {
    const shown = shownPageId ? model.page(shownPageId) : null;
    if (!shown || !shown.slides.length) return null;
    const readingLine = reader.getBoundingClientRect().top + reader.clientHeight / 4;
    const referenceBreak = article.querySelector('.reference-break');
    if (referenceBreak && referenceBreak.getBoundingClientRect().top <= readingLine) return null;
    let slideNumber = article.querySelector('.deck-band') ? null : 1; // over the deck's diagrams: none
    for (const rule of article.querySelectorAll('.page-body .slide-break')) {
      if (rule.getBoundingClientRect().top <= readingLine) slideNumber = Number(rule.dataset.slide);
    }
    return slideNumber;
  };

  // The reader brought to a slide's start: its rule at the top (the first slide, or a diagram: the
  // page's top).
  page.showSlide = function (slide) {
    const rule = typeof slide === 'number' ? article.querySelector('.page-body .slide-break[data-slide="' + slide + '"]') : null;
    reader.scrollTop = rule ? reader.scrollTop + offsetInReader(rule) : 0;
  };

  page.isFolded = isFolded;
  page.toggleFold = (heading) => keepingPlace(heading, () => setFolded(heading, !isFolded(heading)));
  page.foldAll = (heading) => keepingPlace(heading, () => bodyHeadings().forEach((bodyHeading) => setFolded(bodyHeading, true)));
  page.unfoldAll = (heading) => keepingPlace(heading, () => bodyHeadings().forEach((bodyHeading) => setFolded(bodyHeading, false)));

  function missingView(pageId) {
    return [el('header', { class: 'page-head' }, [
      el('h1', { text: 'No such page' }),
      el('p', { class: 'tagline' }, ['No page has the id “' + pageId + '”. ', el('a', { href: '#', text: 'Back to the index' }), '.'])
    ])];
  }

  // ==== the top line's crumb ====

  // On a page "kind :: title", the kind a link to the index; on the index (or no such page) the
  // deck's title.
  function showCrumb(shown) {
    const deckTitle = model.meta.title || 'Deck';
    frame.append(frame.clear(crumb), shown ? [
      el('a', { class: 'crumb-kind', href: frame.href({ page: null }), title: 'The index (gh)', text: model.kindLabel(shown.kind) }),
      el('span', { class: 'crumb-separator', 'aria-hidden': 'true', text: '::' }),
      mathSpan({ class: 'crumb-title' }, shown.title)
    ] : el('span', { class: 'crumb-title', text: deckTitle }));
  }

  // ==== where to look ====

  const headingElement = (headingSlug) => (headingSlug ? article.querySelector('[data-slug="' + CSS.escape(headingSlug) + '"]') : null);

  function flash(element) {
    element.classList.remove('flash');
    void element.offsetWidth; // restart the animation
    element.classList.add('flash');
  }

  // After the figures above have their size, so a heading lands where it will stay.
  function settled() {
    const images = Array.from(article.querySelectorAll('img'));
    return Promise.all(images.map((image) => (image.decode ? image.decode().catch(() => null) : null)));
  }

  // The entry's saved place first (Back and Forward return there), else its heading.
  function position(route, pageChanged) {
    const saved = history.state && typeof history.state.scroll === 'number' ? history.state.scroll : null;
    const heading = headingElement(route.heading);
    if (saved !== null) reader.scrollTop = saved;
    else if (heading) {
      reveal(heading);
      heading.scrollIntoView({ block: 'start' });
      flash(heading);
    } else if (pageChanged) reader.scrollTop = 0;
  }

  function show(detail) {
    const route = detail.route;
    const pageId = route.page || null;
    const pageChanged = pageId !== shownPageId;
    const renderId = ++renderCount;
    clearTimeout(saveTimer); // the place on the entry just left is not this entry's
    page.landing = route.heading;
    if (pageChanged) {
      const shown = pageId ? model.page(pageId) : null;
      frame.clear(article);
      frame.append(article, pageId === null ? indexView() : shown ? pageView(shown) : missingView(pageId));
      article.dataset.page = pageId || '';
      document.title = (shown ? model.plainText(shown.title) + ' · ' : '') + (model.meta.title || 'Deck');
      showCrumb(shown);
      shownPageId = pageId;
      reader.focus({ preventScroll: true });
    }
    settled().then(() => {
      if (renderId !== renderCount) return;
      position(route, pageChanged);
      page.landing = null;
      frame.emit('shown', { route: route });
    });
  }

  // ==== clicks inside the page ====

  function onClick(event) {
    // A mouse click on a link between pages leaves the focus on the reader, not the link: no
    // focus ring on it once a key is pressed (a link reached by Tab and Enter keeps its focus).
    if (event.detail > 0 && event.target.closest('a[href^="#"]')) reader.focus({ preventScroll: true });
    const anchor = event.target.closest('a.anchor');
    if (anchor) {
      event.preventDefault();
      const route = { page: shownPageId, heading: anchor.parentElement.dataset.slug };
      frame.go(route);
      frame.copyToClipboard(frame.absoluteHref(route), 'Link copied', 'Link is in the address bar');
      return;
    }
    // A click on a folded heading's text (not a link in it) opens it.
    const foldedHeading = event.target.closest('.page-body .fold > [data-slug]');
    if (foldedHeading && !event.target.closest('a') && isFolded(foldedHeading)) {
      setFolded(foldedHeading, false);
      return;
    }
    const cite = event.target.closest('button.cite');
    if (cite) {
      const entry = article.querySelector('.references li[data-ref="' + CSS.escape(cite.dataset.ref) + '"]');
      if (entry) {
        // A history entry of its own (same URL), so Back returns from References to the text.
        const centred = reader.scrollTop + offsetInReader(entry) - (reader.clientHeight - entry.offsetHeight) / 2;
        const scroll = Math.round(Math.max(0, Math.min(reader.scrollHeight - reader.clientHeight, centred)));
        frame.go(frame.route, { scroll: scroll });
        reader.scrollTo({ top: scroll, behavior: 'smooth' });
        flash(entry);
      }
    }
  }

  // The reader's place on this history entry, so Back returns to it.
  let saveTimer = null;
  function onScroll() {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => {
      try {
        history.replaceState({ scroll: reader.scrollTop }, '');
      } catch (error) {
        // some file:// pages refuse; Back then lands on the heading or the top
      }
    }, 150);
  }

  // ==== printing ====

  // Ctrl-P prints the whole page: on 'beforeprint' every heading fold, note and the Mentioned by
  // fold opens; on 'afterprint' each closes again as it was, and the reader is back at its place
  // (page.css's print rules hide the chrome).
  let printRestores = []; // what 'afterprint' undoes, one function each

  function restoreAfterPrint() {
    printRestores.forEach((restore) => restore());
    printRestores = [];
  }

  function openForPrint() {
    restoreAfterPrint(); // a second 'beforeprint' with none after the first
    const scrollTop = reader.scrollTop;
    article.querySelectorAll('.fold-body[hidden]').forEach((foldBody) => {
      const hiddenValue = foldBody.getAttribute('hidden');
      foldBody.removeAttribute('hidden');
      printRestores.push(() => foldBody.setAttribute('hidden', hiddenValue));
    });
    article.querySelectorAll('details.note:not([open]), .mentioned-by details:not([open])').forEach((details) => {
      details.open = true;
      printRestores.push(() => (details.open = false));
    });
    // paper prints light (tokens.css): a figure drawn per theme prints its light file
    article.querySelectorAll('img.figure').forEach((image) => {
      const shownFile = image.getAttribute('src');
      if (shownFile === image.dataset.light) return;
      image.setAttribute('src', image.dataset.light);
      printRestores.push(() => image.setAttribute('src', shownFile));
    });
    printRestores.push(() => (reader.scrollTop = scrollTop));
  }

  page.mount = function (readerElement, articleElement, crumbElement) {
    reader = readerElement;
    article = articleElement;
    crumb = crumbElement;
    article.addEventListener('click', onClick);
    reader.addEventListener('scroll', onScroll, { passive: true });
    frame.on('route', show);
    window.addEventListener('beforeprint', openForPrint);
    window.addEventListener('afterprint', restoreAfterPrint);
    show({ route: frame.route, previous: null });
  };
})();
