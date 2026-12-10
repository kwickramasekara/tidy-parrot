"""The vocabulary eval's sentences and dictionary, from #3's tuning (restored unchanged, so its numbers compare).

Markup: {Canonical|how TTS should say it} or {Canonical}. The reference text uses the canonical form; the clip uses the
spoken form. Every {…} is a term the output must contain, spelled and cased exactly.
"""
import re

JARGON = [
    "Open a ticket in {Jira} under the {Pencilwrench|pencil wrench} project.",
    "Check the {PostHog|post hog} funnel and the {Datadog|data dog} dashboard.",
    "Ask {Claude} to refactor the component.",
    "Run {ast-grep|A S T grep} to find every call to the old hook.",
    "{Fallow} found three unused exports in the utils folder.",
    "I'm using {Claude Code} to write the {Playwright} tests.",
    "Let's migrate from {Webpack} to {Vite|veet}.",
    "Run {pnpm|P N P M} install and then start the dev server.",
    "The {Next.js|next J S} app router broke our redirects.",
    "Wrap the list in {Suspense} and add an error boundary.",
    "The {useEffect|use effect} runs twice in strict mode.",
    "Move that state into {Zustand|zoo stand} instead of {Redux}.",
    "We validate the form with {Zod} schemas.",
    "Use {TanStack Query|tan stack query} for the data fetching.",
    "Style it with {Tailwind} and the {shadcn|shad C N} button.",
    "{Storybook} is failing on the {Chromatic} build.",
    "Add a {Vitest|vee test} test for the date formatter.",
    "The {ESLint|E S lint} config conflicts with {Prettier}.",
    "We switched from {Prettier} to {Biome|bye ohm}.",
    "Deploy the preview to {Vercel|ver sell}.",
    "The {Cloudflare} worker is returning a {CORS|cors} error.",
    "Generate types from the {GraphQL|graph Q L} schema.",
    "Add a {tRPC|T R P C} router for the settings page.",
    "The {Prisma|prizma} migration failed on the {Supabase|soupa base} database.",
    "{Drizzle} is lighter than {Prisma|prizma}.",
    "The {LCP|L C P} regressed after we added the hero image.",
    "Run {Lighthouse} on the checkout page.",
    "Our {Sentry} alerts spiked after the release.",
    "{TypeScript} complains that the prop is possibly undefined.",
    "Convert this file from {JSX|J S X} to {TSX|T S X}.",
    "Use {useMemo|use memo} so the list doesn't rerender.",
    "Wrap the handler in {useCallback|use callback}.",
    "Store the timer in a {useRef|use ref}.",
    "{Svelte|svelt} components compile away at build time.",
    "We prototyped it in {SvelteKit|svelt kit} first.",
    "{Nuxt} handles the routing for the {Vue|view} app.",
    "{Astro} islands keep the page mostly static.",
    "The {Remix} loader fetches the user.",
    "{Turborepo|turbo repo} caches the builds across the monorepo.",
    "Bundle the library with {esbuild|E S build}.",
    "Mock the API with {MSW|M S W} in the tests.",
    "Use {React Testing Library} for the component tests.",
    "Switch the scripts over to {Bun}.",
    "{Deno|dee no} has built in {TypeScript} support.",
    "Upgrade {Node.js|node J S} to the latest version.",
    "The {Figma} file has the new spacing tokens.",
    "Animate it with {Framer Motion}.",
    "Render the chart with {D3|D three}.",
    "We use {Three.js|three J S} for the product viewer.",
    "Translate the strings with {i18next|I eighteen next}.",
    "Format dates with {date-fns|date F N S}.",
    "Ship the mobile app with {Expo} and {React Native}.",
    "Feature flags live in {LaunchDarkly|launch darkly}.",
    "The {WebSocket|web socket} connection drops after a minute.",
    "Store the {JWT|J W T} in an HTTP only cookie.",
    "Run {Knip|nip} to find unused dependencies.",
    "Compare {Fallow} with {Knip|nip} on the monorepo.",
    "Use {npx|N P X} to run the codemod.",
    "Kick off the {Cypress} suite in CI.",
    "{Puppeteer} takes the screenshots.",
    "The {SSR|S S R} output doesn't match after hydration.",
    "{Jotai|joe tie} atoms are simpler than {Redux}.",
    "Install the {Radix|ray dix} primitives for the dialog.",
    "Add {PostCSS|post C S S} nesting to the config.",
    "{Rollup|roll up} builds the package for {npm|N P M}.",
    "The {Axios|axios} interceptor refreshes the token.",
    "{Lodash|low dash} debounce is overkill here.",
    "Open it in {VS Code|V S code}.",
    "{Cursor} and {Claude Code} both edited the file.",
    "File a {Linear} issue for the regression.",
    "Post the {Datadog|data dog} link in {Slack}.",
    "The {OAuth|oh auth} redirect fails on Safari.",
    "Load the {WebAssembly|web assembly} module lazily.",
    "{Electron} wraps the desktop build.",
    "Turn on {Turbopack|turbo pack} to speed up dev builds.",
    "Ask {Claude} to explain the {ast-grep|A S T grep} rule.",
    "{PostHog|post hog} session replay shows the bug.",
    "The {Pencilwrench|pencil wrench} dashboard uses {React} and {Tailwind}.",
    "Point {Wrangler} at the staging account.",
    "The {Apollo} client caches the query.",
    "The {CLS|C L S} score jumped on mobile.",
    "Measure {INP|I N P} on the search page.",
    "{Qwik|quick} resumes instead of hydrating.",
    "{SolidJS|solid J S} signals feel like {Preact|pre act} signals.",
    "Use {styled-components|styled components} only in the legacy app.",
    "The {Sass|sass} variables are still in the old theme.",
    "{Netlify|net lify} functions handle the form.",
    "Run {Fallow} before you open the pull request.",
    "{GitHub} Actions runs the {Playwright} suite.",
    "{Claude} wrote the {Vitest|vee test} mocks for {PostHog|post hog}.",
]

# No dictionary term should appear in the output unless the reference has it. Many are traps: everyday words that a
# boosted term could overwrite.
CONTROL = [
    "We need to react quickly to the outage.",
    "Next, let's look at the second slide.",
    "I like the view from the office window.",
    "Leave the field fallow for a year.",
    "The cloud bill went up this month.",
    "We did a post hoc analysis of the results.",
    "Feed the dog before you check the data.",
    "That's a solid plan, so let's remix the intro.",
    "Grab a bun and a coffee before the meeting.",
    "The cursor blinks on the screen.",
    "Linear growth is fine for now.",
    "The lighthouse keeper rang the bell.",
    "There's some slack in the schedule.",
    "I'll call you back in 10 minutes.",
    "The quick brown fox jumps over the lazy dog.",
    "Please send me the report by Friday afternoon.",
    "A pencil and a wrench are on the table.",
    "The farmer sold a hog at the post office.",
    "Claude Monet painted water lilies.",
    "The suspense in that movie was great.",
    "Use the remote to change the view.",
    "The node in the graph has three edges.",
    "The electron microscope is broken.",
    "We grabbed lunch at a deli near the station.",
    "Let me think about it and get back to you tomorrow.",
    "The storybook ending surprised everyone.",
    "Drizzle the sauce over the pasta.",
    "We need a quick fix for the login page.",
    "My expo badge is in the car.",
    "The cypress trees line the road.",
]

_EXTRA_TERMS = [
    "JavaScript", "Angular", "Solid", "Yarn", "Jest", "Rollup", "Lerna", "Nx", "oxlint", "Copilot", "Confluence",
    "Firebase", "Chromium", "Tauri", "React Query", "Core Web Vitals", "useState", "useContext", "useReducer",
    "Server Components", "Tailwind CSS", "Testing Library", "Mantine", "Chakra", "Material UI", "Ant Design",
    "Emotion", "Stylelint", "Husky", "lint-staged", "Changesets", "Docusaurus", "Contentful", "Sanity", "Stripe",
    "Algolia", "Auth0", "Clerk", "Upstash", "Neon", "PlanetScale", "Hono", "Fastify", "Express", "NestJS",
    "Bootstrap", "jQuery", "Webpack", "Babel", "SWC", "Parcel", "Snowpack", "Gatsby", "Ember", "Alpine.js", "htmx",
]

TERM_RE = re.compile(r"\{([^}|]+)(?:\|([^}]+))?\}")


def parse(marked):
    ref = TERM_RE.sub(lambda m: m.group(1), marked)
    spoken = TERM_RE.sub(lambda m: m.group(2) or m.group(1), marked)
    terms = [m.group(1) for m in TERM_RE.finditer(marked)]
    return ref, spoken, terms


DICTIONARY = sorted({t for s in JARGON for t in parse(s)[2]} | set(_EXTRA_TERMS))

# Tuning uses dev, and held-out sentences in other voices check the result. Held-out then helped choose between weights,
# so "fresh" reads the held-out sentences in voices that no choice has seen, for a last check after a retune.
VOICES = {
    "dev": ["Samantha", "Daniel", "Karen"],
    "held-out": ["Moira", "Rishi", "Tessa"],
    "fresh": ["Aman", "Reed (English (UK))", "Shelley (English (US))"],
}
SENTENCES = {"dev": "dev", "held-out": "held-out", "fresh": "held-out"}


def items():
    """(id, split, kind, ref, spoken, terms). Even-indexed sentences are dev, odd ones held-out."""
    out = []
    for kind, group in (("jargon", JARGON), ("control", CONTROL)):
        for i, marked in enumerate(group):
            ref, spoken, terms = parse(marked)
            out.append((f"{kind[0]}{i:03d}", "dev" if i % 2 == 0 else "held-out", kind, ref, spoken, terms))
    return out
