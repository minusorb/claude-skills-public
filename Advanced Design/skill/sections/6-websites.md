## 6. Websites

- Words first. Write the real copy before any layout: what it is, who it is for, why this one. Then read the headings alone; they should tell this client's story and nobody else's.
- The first screen says what the thing is and shows it. No slogan that fits any company, no stock second button.
- A whole site, not a hero and a sampler: everything the client has to say, usually six to nine sections, each built around something worth looking at (the product working, a photograph, real numbers set large, something to try). A heading over a paragraph is an unfinished section.
- Sections differ in build. The same block repeated down the page is a template; change the structure when the content changes.
- Show the real thing. Software: the interface itself, built and working, not a grey mock. A place, food, people, an object: a few large photographs the user supplied. With no pictures to show, type and colour carry the page; draw nothing just for mood.
- Navigation and footer are designed parts with real links and real information.
- Design the phone layout as its own composition, then check it at 390 and 1440 wide in the browser.
- CSS: watch selector specificity. A type selector (`.section`) and an element one (`.cta`) easily cancel each other, mostly on padding and margin between sections.
- Build: semantic HTML, colours and type as tokens on `:root`, fluid sizes with `clamp()`, fonts with a real fallback so the page does not jump, one thing the visitor can try.
- Scale ambition to the page's job. A page that persuades gets full commitment; a tool people work in or a page people read gets precision and restraint.
