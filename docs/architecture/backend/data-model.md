# Data Model

The backend uses a single database whose tables are grouped into domains with distinct
responsibilities. This page maps those domains, explains which foreign keys cascade on
delete, and describes how entities relate across domain boundaries. It complements the
[Persistence Layer](/architecture/backend/persistence), which covers SQLAlchemy,
repositories, and migrations.

Every table shares the same base columns: a 12-character nanoid primary key (`id`) and UTC
`created_at` and `updated_at` timestamps. They are covered in the persistence guide and
left out of the diagrams below.

## 1. Ownership is written in the delete rules

Every foreign key in this schema declares what happens when its target row is deleted.
Looking at those delete rules shows which rows are dependent child records and which are
independent references. Figure 1 shows the three arrow styles used in the diagrams below.

<Figure tag="Figure 1" title="Foreign-key delete rules and embedded JSON" id="fig-ownership-legend">
<svg viewBox="0 0 780 300" role="img" aria-label="Ownership relationship legend" style="font-family:var(--vp-font-family-base)">
  <defs>
    <marker id="tbm-ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M0 0 L10 5 L0 10 z" fill="var(--tbm-dgm-arrow)"/>
    </marker>
    <marker id="tbm-ah-data" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M0 0 L10 5 L0 10 z" fill="var(--tbm-dgm-data)"/>
    </marker>
    <marker id="tbm-ah-accent" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M0 0 L10 5 L0 10 z" fill="var(--tbm-dgm-accent)"/>
    </marker>
  </defs>
  <!-- owns -->
  <g font-size="12" text-anchor="middle">
    <rect x="30" y="34" width="120" height="38" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="90" y="58" fill="var(--tbm-dgm-ink)">Character</text>
    <rect x="270" y="34" width="120" height="38" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="330" y="58" fill="var(--tbm-dgm-ink)">Chat</text>
  </g>
  <line x1="150" y1="53" x2="266" y2="53" stroke="var(--tbm-dgm-data)" stroke-width="2.4" marker-end="url(#tbm-ah-data)"/>
  <text x="210" y="44" text-anchor="middle" font-size="11" font-weight="700" fill="var(--tbm-dgm-data)">cascade</text>
  <text x="410" y="49" font-size="12.5" font-weight="700" fill="var(--tbm-dgm-ink)">Composition · ON DELETE CASCADE</text>
  <text x="410" y="67" font-size="11.5" fill="var(--tbm-dgm-ink-2)">Deleting the parent deletes its child rows.</text>
  <!-- references -->
  <g font-size="12" text-anchor="middle">
    <rect x="30" y="128" width="120" height="38" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="90" y="152" fill="var(--tbm-dgm-ink)">Chat</text>
    <rect x="270" y="128" width="120" height="38" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="330" y="152" font-size="11" fill="var(--tbm-dgm-ink)">ModelRegistry</text>
  </g>
  <line x1="150" y1="147" x2="266" y2="147" stroke="var(--tbm-dgm-arrow)" stroke-width="2" stroke-dasharray="6 4" marker-end="url(#tbm-ah)"/>
  <text x="210" y="138" text-anchor="middle" font-size="11" font-weight="700" fill="var(--tbm-dgm-ink-2)">refs</text>
  <text x="410" y="143" font-size="12.5" font-weight="700" fill="var(--tbm-dgm-ink)">Reference · ON DELETE SET NULL</text>
  <text x="410" y="161" font-size="11.5" fill="var(--tbm-dgm-ink-2)">Deleting the target sets the foreign key to NULL.</text>
  <!-- model route upstream note (formerly protected ModelFamily ref) -->
  <g font-size="12" text-anchor="middle">
    <rect x="30" y="222" width="120" height="38" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="90" y="246" font-size="11" fill="var(--tbm-dgm-ink)">ModelRegistry</text>
    <rect x="270" y="222" width="120" height="38" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="330" y="246" font-size="11" fill="var(--tbm-dgm-ink)">capabilities JSON</text>
  </g>
  <line x1="150" y1="241" x2="266" y2="241" stroke="var(--tbm-dgm-accent)" stroke-width="2.4" marker-end="url(#tbm-ah-accent)"/>
  <text x="208" y="232" text-anchor="middle" font-size="11" font-weight="700" fill="var(--tbm-dgm-accent)">stores</text>
  <text x="410" y="237" font-size="12.5" font-weight="700" fill="var(--tbm-dgm-ink)">Embedded JSON · resolved at runtime</text>
  <text x="410" y="255" font-size="11.5" fill="var(--tbm-dgm-ink-2)">Live/models.dev metadata + overrides layered over 11 contract archetypes.</text>
</svg>
<template #caption>

A solid green arrow marks a cascading foreign key (`ON DELETE CASCADE`): deleting the
source row also deletes the target rows. A dashed arrow marks a nullable reference
(`ON DELETE SET NULL`): deleting the target clears the foreign key, so a chat stays usable
after its model is deleted. A solid amber arrow shows embedded JSON (`capabilities`)
resolved at runtime from live and `models.dev` metadata plus overrides over 11 contract
archetypes. The diagrams below use these same arrow styles.

</template>
</Figure>

A chat still opens if its model, template, preset, or persona is deleted, because those
foreign keys use `ON DELETE SET NULL` and the chat stores **name snapshots** to keep
history readable. Deleting a character removes its chats, messages, and lorebooks
immediately because those foreign keys cascade.

## 2. The domain map

The schema is grouped into six domains plus a write-only observability sink. The code
follows these same boundaries as [vertical slices](/architecture/backend/project-structure).
Cascading foreign keys stay within a domain where possible, and links across domains are
generally nullable references (`ON DELETE SET NULL`).

<Figure tag="Figure 2" title="Entities grouped into domains, with cross-domain links" id="fig-domain-map">
<svg viewBox="0 0 960 615" role="img" aria-label="Data model domain map" style="font-family:var(--vp-font-family-base)">
  <defs>
    <marker id="dm-ah" viewBox="0 0 10 10" refX="9" refY="5" markerUnits="userSpaceOnUse" markerWidth="9" markerHeight="9" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="var(--tbm-dgm-arrow)"/></marker>
    <marker id="dm-ah-data" viewBox="0 0 10 10" refX="9" refY="5" markerUnits="userSpaceOnUse" markerWidth="9" markerHeight="9" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="var(--tbm-dgm-data)"/></marker>
    <marker id="dm-ah-accent" viewBox="0 0 10 10" refX="9" refY="5" markerUnits="userSpaceOnUse" markerWidth="9" markerHeight="9" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="var(--tbm-dgm-accent)"/></marker>
  </defs>
  <g stroke-dasharray="5 4">
    <rect x="24" y="48" width="264" height="196" rx="12" fill="var(--tbm-dgm-accent-soft)" stroke="var(--tbm-dgm-accent)" stroke-opacity=".6"/>
    <rect x="348" y="48" width="264" height="196" rx="12" fill="var(--tbm-dgm-backend-soft)" stroke="var(--tbm-dgm-backend)" stroke-opacity=".6"/>
    <rect x="672" y="48" width="264" height="196" rx="12" fill="var(--tbm-dgm-provider-soft)" stroke="var(--tbm-dgm-provider)" stroke-opacity=".6"/>
    <rect x="24" y="284" width="264" height="138" rx="12" fill="var(--tbm-dgm-data-soft)" stroke="var(--tbm-dgm-data)" stroke-opacity=".6"/>
    <rect x="348" y="284" width="264" height="138" rx="12" fill="var(--tbm-dgm-brand-soft)" stroke="var(--tbm-dgm-brand)" stroke-opacity=".6"/>
    <rect x="672" y="284" width="264" height="312" rx="12" fill="var(--tbm-dgm-frontend-soft)" stroke="var(--tbm-dgm-frontend)" stroke-opacity=".6"/>
    <rect x="24" y="462" width="588" height="80" rx="12" fill="var(--tbm-dgm-surface-2)" stroke="var(--tbm-dgm-border)"/>
  </g>
  <g font-size="11.5" font-weight="700" letter-spacing=".04em">
    <text x="40" y="70" fill="var(--tbm-dgm-accent)">CHARACTERS &amp; PERSONAS</text>
    <text x="364" y="70" fill="var(--tbm-dgm-backend)">CONVERSATIONS</text>
    <text x="688" y="70" fill="var(--tbm-dgm-provider)">PROVIDERS &amp; MODELS</text>
    <text x="40" y="306" fill="var(--tbm-dgm-data)">WORLD &amp; LORE</text>
    <text x="364" y="306" fill="var(--tbm-dgm-brand)">KNOWLEDGE &amp; RAG</text>
    <text x="688" y="306" fill="var(--tbm-dgm-frontend)">PROMPT BUILDING</text>
    <text x="40" y="484" fill="var(--tbm-dgm-faint)">OBSERVABILITY · write-only sink</text>
  </g>
  <g fill="none">
    <line x1="480" y1="116" x2="480" y2="138" stroke="var(--tbm-dgm-data)" stroke-width="2.2" marker-end="url(#dm-ah-data)"/>
    <line x1="480" y1="174" x2="480" y2="196" stroke="var(--tbm-dgm-data)" stroke-width="2.2" marker-end="url(#dm-ah-data)"/>
    <line x1="804" y1="106" x2="804" y2="120" stroke="var(--tbm-dgm-data)" stroke-width="2.2" marker-end="url(#dm-ah-data)"/>
    <line x1="804" y1="162" x2="804" y2="148" stroke="var(--tbm-dgm-data)" stroke-width="2.2" marker-end="url(#dm-ah-data)"/>
    <line x1="804" y1="190" x2="804" y2="204" stroke="var(--tbm-dgm-accent)" stroke-width="2.2" marker-end="url(#dm-ah-accent)"/>
    <line x1="156" y1="352" x2="156" y2="374" stroke="var(--tbm-dgm-data)" stroke-width="2.2" marker-end="url(#dm-ah-data)"/>
    <line x1="804" y1="352" x2="804" y2="374" stroke="var(--tbm-dgm-data)" stroke-width="2.2" marker-end="url(#dm-ah-data)"/>
    <line x1="804" y1="432" x2="804" y2="410" stroke="var(--tbm-dgm-data)" stroke-width="2.2" marker-end="url(#dm-ah-data)"/>
    <line x1="480" y1="374" x2="480" y2="352" stroke="var(--tbm-dgm-faint)" stroke-width="1.6" stroke-dasharray="2 3" marker-end="url(#dm-ah)"/>
    <line x1="240" y1="98" x2="394" y2="98" stroke="var(--tbm-dgm-data)" stroke-width="2.2" marker-end="url(#dm-ah-data)"/>
    <path d="M240 110 H306 V334 H242" stroke="var(--tbm-dgm-data)" stroke-width="2.2" marker-end="url(#dm-ah-data)"/>
    <line x1="540" y1="316" x2="540" y2="240" stroke="var(--tbm-dgm-data)" stroke-width="2.2" marker-end="url(#dm-ah-data)"/>
    <path d="M396 110 H318 V156 H242" stroke="var(--tbm-dgm-arrow)" stroke-width="1.8" stroke-dasharray="6 4" marker-end="url(#dm-ah)"/>
    <path d="M564 98 H642 V176 H718" stroke="var(--tbm-dgm-arrow)" stroke-width="1.8" stroke-dasharray="6 4" marker-end="url(#dm-ah)"/>
    <path d="M564 110 H654 V334 H718" stroke="var(--tbm-dgm-arrow)" stroke-width="1.8" stroke-dasharray="6 4" marker-end="url(#dm-ah)"/>
    <path d="M888 176 H910 V334 H890" stroke="var(--tbm-dgm-arrow)" stroke-width="1.6" stroke-dasharray="6 4" marker-end="url(#dm-ah)"/>
  </g>
  <g font-size="12" text-anchor="middle">
    <rect x="72" y="80" width="168" height="36" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="156" y="103" fill="var(--tbm-dgm-ink)">Character</text>
    <rect x="72" y="138" width="168" height="36" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="156" y="161" fill="var(--tbm-dgm-ink)">Persona</text>
    <rect x="396" y="80" width="168" height="36" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-backend)" stroke-width="1.8"/><text x="480" y="103" font-weight="700" fill="var(--tbm-dgm-ink)">Chat</text>
    <rect x="396" y="138" width="168" height="36" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="480" y="161" fill="var(--tbm-dgm-ink)">Message</text>
    <rect x="396" y="196" width="168" height="36" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="480" y="219" fill="var(--tbm-dgm-ink)">MessageAlternative</text>
    <rect x="720" y="78" width="168" height="28" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="804" y="96" fill="var(--tbm-dgm-ink)">Provider</text>
    <rect x="720" y="120" width="168" height="28" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="804" y="138" fill="var(--tbm-dgm-ink)">ModelRoute</text>
    <rect x="720" y="162" width="168" height="28" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="804" y="180" fill="var(--tbm-dgm-ink)">ModelRegistry</text>
    <rect x="720" y="204" width="168" height="28" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border)" stroke-dasharray="3 2"/><text x="804" y="222" font-size="10.5" fill="var(--tbm-dgm-ink-2)">capabilities JSON</text>
    <rect x="72" y="316" width="168" height="36" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="156" y="339" fill="var(--tbm-dgm-ink)">Lorebook</text>
    <rect x="72" y="374" width="168" height="36" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="156" y="397" fill="var(--tbm-dgm-ink)">LoreEntry</text>
    <rect x="396" y="316" width="168" height="36" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="480" y="339" fill="var(--tbm-dgm-ink)">DataBankEntry</text>
    <rect x="396" y="374" width="168" height="36" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="480" y="397" fill="var(--tbm-dgm-ink)">Embedding</text>
    <rect x="720" y="316" width="168" height="36" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="804" y="339" fill="var(--tbm-dgm-ink)">PromptTemplate</text>
    <rect x="720" y="374" width="168" height="36" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="804" y="397" fill="var(--tbm-dgm-ink)">TemplateFragment</text>
    <rect x="720" y="432" width="168" height="36" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="804" y="455" fill="var(--tbm-dgm-ink)">PromptFragment</text>
    <rect x="720" y="490" width="168" height="36" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="804" y="513" fill="var(--tbm-dgm-ink)">Preset</text>
    <rect x="720" y="548" width="168" height="36" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="804" y="571" fill="var(--tbm-dgm-ink)">Profile</text>
    <rect x="48" y="494" width="168" height="36" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="132" y="517" fill="var(--tbm-dgm-ink)">LlmAuditLog</text>
    <rect x="236" y="494" width="168" height="36" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="320" y="517" fill="var(--tbm-dgm-ink)">HttpLog</text>
    <rect x="424" y="494" width="168" height="36" rx="8" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/><text x="508" y="517" fill="var(--tbm-dgm-ink)">ErrorLog</text>
  </g>
  <g text-anchor="middle">
    <text x="317" y="90" font-size="10.5" font-weight="700" fill="var(--tbm-dgm-data)">cascade</text>
    <text x="330" y="266" font-size="10.5" font-weight="700" fill="var(--tbm-dgm-data)">cascade</text>
    <rect x="460" y="255" width="112" height="15" rx="3" fill="var(--tbm-dgm-surface-2)"/>
    <text x="516" y="266" font-size="10.5" font-weight="700" fill="var(--tbm-dgm-data)">scoped to (cascades)</text>
    <rect x="244" y="139" width="70" height="14" rx="3" fill="var(--tbm-dgm-surface-2)"/>
    <text x="279" y="150" font-size="10.5" fill="var(--tbm-dgm-ink-2)">refs persona</text>
    <text x="602" y="90" font-size="10.5" fill="var(--tbm-dgm-ink-2)">refs registry</text>
    <rect x="598" y="245" width="122" height="15" rx="3" fill="var(--tbm-dgm-surface-2)"/>
    <text x="659" y="256" font-size="10.5" fill="var(--tbm-dgm-ink-2)">refs template · preset</text>
    <text x="916" y="256" text-anchor="start" font-size="10" fill="var(--tbm-dgm-ink-2)">refs</text>
    <text x="836" y="116" font-size="10" font-weight="700" fill="var(--tbm-dgm-data)">cascade</text>
    <text x="836" y="158" font-size="10" font-weight="700" fill="var(--tbm-dgm-data)">cascade</text>
    <text x="836" y="200" font-size="10" fill="var(--tbm-dgm-accent)">embeds</text>
    <text x="522" y="366" font-size="9.5" fill="var(--tbm-dgm-faint)">indexes</text>
  </g>
</svg>
<template #caption>

Inside each domain, cascading foreign keys (green) run from parent to child: deleting a
`Character` removes its `Chat` rows, deleting a `Chat` removes its `Message` rows and
their `MessageAlternative` rows, deleting a `Lorebook` removes its `LoreEntry` rows,
deleting a `Provider` removes its `ModelRoute` rows, and deleting either a `PromptTemplate`
or a `PromptFragment` removes the `TemplateFragment` join rows referencing it. The dashed
cross-domain arrows are nullable references: a `Chat` references a model, template, preset,
and persona (plus an optional **task model**, usually a cheaper model for titles and
suggestions, falling back to the main model when unset). A `ModelRegistry` resolves to a
provider through its active `ModelRoute` and stores live or `models.dev` capability
metadata (plus user overrides) layered over built-in contract archetypes. `Profile` has no
parent and no child tables; it only groups references to apply as a loadout (see §4).
Nothing references the observability tables.

</template>
</Figure>

## 3. The Chat aggregate

`Chat` ties together the records needed to generate a reply. It has one parent character,
four prompt-composition references (shown in Figure 3), an optional task model for
auxiliary calls, and plain-string name snapshots.

<Figure tag="Figure 3" title="Everything a Chat pulls together" id="fig-chat-aggregate">
<svg viewBox="0 0 820 540" role="img" aria-label="The Chat aggregate" style="font-family:var(--vp-font-family-base)">
  <defs>
    <marker id="ca-ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="var(--tbm-dgm-arrow)"/></marker>
    <marker id="ca-ah-data" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="var(--tbm-dgm-data)"/></marker>
  </defs>
  <!-- owner -->
  <rect x="330" y="24" width="160" height="42" rx="9" fill="var(--tbm-dgm-accent-soft)" stroke="var(--tbm-dgm-accent)"/>
  <text x="410" y="45" text-anchor="middle" font-size="13" font-weight="700" fill="var(--tbm-dgm-ink)">Character</text>
  <text x="410" y="59" text-anchor="middle" font-size="10.5" fill="var(--tbm-dgm-ink-2)">parent (cascade)</text>
  <!-- chat -->
  <rect x="305" y="118" width="210" height="58" rx="10" fill="var(--tbm-dgm-backend-soft)" stroke="var(--tbm-dgm-backend)" stroke-width="1.6"/>
  <text x="410" y="143" text-anchor="middle" font-size="14" font-weight="700" fill="var(--tbm-dgm-ink)">Chat</text>
  <text x="410" y="161" text-anchor="middle" font-size="10.5" fill="var(--tbm-dgm-ink-2)">chat session</text>
  <!-- owned messages -->
  <rect x="330" y="228" width="160" height="38" rx="9" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/>
  <text x="410" y="252" text-anchor="middle" font-size="12.5" fill="var(--tbm-dgm-ink)">Message</text>
  <rect x="305" y="300" width="210" height="38" rx="9" fill="var(--tbm-dgm-surface)" stroke="var(--tbm-dgm-border-strong)"/>
  <text x="410" y="324" text-anchor="middle" font-size="12.5" fill="var(--tbm-dgm-ink)">MessageAlternative (swipes)</text>
  <!-- references left -->
  <rect x="40" y="112" width="150" height="34" rx="8" fill="var(--tbm-dgm-provider-soft)" stroke="var(--tbm-dgm-provider)"/>
  <text x="115" y="134" text-anchor="middle" font-size="12" fill="var(--tbm-dgm-ink)">ModelRegistry</text>
  <rect x="40" y="160" width="150" height="34" rx="8" fill="var(--tbm-dgm-accent-soft)" stroke="var(--tbm-dgm-accent)"/>
  <text x="115" y="182" text-anchor="middle" font-size="12" fill="var(--tbm-dgm-ink)">Persona</text>
  <!-- references right -->
  <rect x="630" y="112" width="150" height="34" rx="8" fill="var(--tbm-dgm-frontend-soft)" stroke="var(--tbm-dgm-frontend)"/>
  <text x="705" y="134" text-anchor="middle" font-size="12" fill="var(--tbm-dgm-ink)">PromptTemplate</text>
  <rect x="630" y="160" width="150" height="34" rx="8" fill="var(--tbm-dgm-frontend-soft)" stroke="var(--tbm-dgm-frontend)"/>
  <text x="705" y="182" text-anchor="middle" font-size="12" fill="var(--tbm-dgm-ink)">Preset</text>
  <!-- provenance -->
  <rect x="255" y="392" width="310" height="56" rx="10" fill="var(--tbm-dgm-surface-2)" stroke="var(--tbm-dgm-border)"/>
  <text x="410" y="414" text-anchor="middle" font-size="11.5" font-weight="700" fill="var(--tbm-dgm-ink)">Provenance snapshots (plain strings, not FKs)</text>
  <text x="410" y="432" text-anchor="middle" font-size="10.5" fill="var(--tbm-dgm-ink-2)">initial_profile_name · last_profile_name · model_name</text>
  <!-- owns arrows (green) -->
  <line x1="410" y1="66" x2="410" y2="116" stroke="var(--tbm-dgm-data)" stroke-width="2.4" marker-end="url(#ca-ah-data)"/>
  <text x="424" y="94" font-size="10.5" font-weight="700" fill="var(--tbm-dgm-data)">cascade</text>
  <line x1="410" y1="176" x2="410" y2="226" stroke="var(--tbm-dgm-data)" stroke-width="2.4" marker-end="url(#ca-ah-data)"/>
  <text x="424" y="204" font-size="10.5" font-weight="700" fill="var(--tbm-dgm-data)">cascade</text>
  <line x1="410" y1="266" x2="410" y2="298" stroke="var(--tbm-dgm-data)" stroke-width="2.4" marker-end="url(#ca-ah-data)"/>
  <text x="424" y="288" font-size="10.5" font-weight="700" fill="var(--tbm-dgm-data)">cascade</text>
  <!-- ref arrows (dashed) -->
  <g fill="none" stroke="var(--tbm-dgm-arrow)" stroke-width="1.8" stroke-dasharray="6 4">
    <path d="M305 147 H250 V129 H192" marker-end="url(#ca-ah)"/>
    <path d="M305 147 H250 V177 H192" marker-end="url(#ca-ah)"/>
    <path d="M515 147 H570 V129 H628" marker-end="url(#ca-ah)"/>
    <path d="M515 147 H570 V177 H628" marker-end="url(#ca-ah)"/>
  </g>
  <text x="410" y="14" text-anchor="middle" font-size="10" fill="var(--tbm-dgm-ink-2)">dashed = reference (SET NULL)</text>
  <line x1="410" y1="338" x2="410" y2="390" stroke="var(--tbm-dgm-faint)" stroke-width="1.4" stroke-dasharray="2 3"/>
</svg>
<template #caption>

A `Chat` belongs to one `Character` (deleting the character cascades to the chat) and
parents its `Message` rows, each of which parents its swipe `MessageAlternative` rows. Its
other links are nullable references: `ModelRegistry` (used twice, for the main model and
optional task model), `Persona`, `PromptTemplate`, and `Preset` all use
`ON DELETE SET NULL`, so deleting them leaves the chat intact. Plain-string **snapshots**
(`model_name`, `initial_profile_name`, and `last_profile_name`) preserve the names that
were in use even after a referenced record is deleted.

</template>
</Figure>

Applying a **profile** (a loadout) to a chat via `POST /api/chats/{id}/profile` copies that
profile's references (template, preset, persona, model, and task model) onto the chat and
saves the profile name in `last_profile_name`. No foreign key links the chat to the
profile, so profiles can be edited or deleted without affecting existing chats.

## 4. Domain reference

The six domains and their entities, with the columns that carry the relationships. Full
column definitions are in the ORM models under
[`core/persistence/models/`](https://github.com/delfianto/the-bannered-mare/tree/main/backend/src/core/persistence/models).

### Characters & Personas

| Entity | Table | Owns | References | Notes |
|--------|-------|------|-----------|-------|
| `Character` | `characters` | `Chat`, `Lorebook`, scoped `DataBankEntry` | — | The NPC the LLM plays. Stores card fields (personality, scenario, greetings, example dialogues), a `gender` enum, and free-text card metadata. |
| `Persona` | `personas` | — | — | The user's own role. `is_default` picks the one applied to new chats. Referenced by `Chat` and `Profile`. |

### Conversations

| Entity | Table | Owns | References | Notes |
|--------|-------|------|-----------|-------|
| `Chat` | `chats` | `Message` | `Character` (parent), `ModelRegistry` (×2: main + optional task model), `PromptTemplate`, `Persona`, `Preset` | The session. See [§3](#_3-the-chat-aggregate). Carries `model_name` and profile-name snapshots. |
| `Message` | `messages` | `MessageAlternative` | `Chat` (parent) | `role` (enum: user/assistant/system), `content`, cached `token_count`, optional `reasoning_content`, and `active_index` picking the live swipe. |
| `MessageAlternative` | `message_alternatives` | — | `Message` (parent) | A regenerated "swipe". Ordered by `ordinal`. |

### World & Lore

| Entity | Table | Owns | References | Notes |
|--------|-------|------|-----------|-------|
| `Lorebook` | `lorebooks` | `LoreEntry` | `Character` (parent, **nullable**) | A null `character_id` with `is_global = true` applies to every chat. |
| `LoreEntry` | `lore_entries` | — | `Lorebook` (parent) | A keyword-triggered entry with primary and secondary `keys`, `secondary_logic` (enum), `position` (enum), `depth`, `priority`, and toggles for regex, whole-word, and case sensitivity. |

### Providers & Models

| Entity | Table | Owns | References | Notes |
|--------|-------|------|-----------|-------|
| `Provider` | `providers` | `ModelRoute` | — | An API connection. `provider_type` (enum: openai, anthropic, google, openrouter, xai, ollama, lmstudio, opencode, opencode_go, custom). API keys are read from environment variables and not stored in the DB. |
| `ModelRegistry` | `model_registry` | `ModelRoute` | `PromptTemplate`, `ModelRoute` (**active_route**) | The canonical model selected by users: a provider-independent `slug`, per-model `parameters` overrides, and `capabilities` JSONB (live/`models.dev` metadata plus `overrides`). Resolves to a provider through `active_route`. Referenced by chats and profiles. |
| `ModelRoute` | `model_routing` | — | `ModelRegistry` (parent), `Provider` (parent) | A binding to one provider: `provider_id`, that provider's `model_identifier`, `enabled`, and `upstream_available` (set to `false` on live sync if the model disappears, without deleting the row). `UNIQUE(model_registry_id, provider_id)` and `UNIQUE(provider_id, model_identifier)`. |

### Prompt Building

| Entity | Table | Owns | References | Notes |
|--------|-------|------|-----------|-------|
| `PromptTemplate` | `prompt_templates` | `TemplateFragment` | — | `component_order`, a `components_enabled` map, and a Jinja2 `system_template`. Referenced by `Chat`, `ModelRegistry`, and `Profile`. |
| `PromptFragment` | `prompt_fragments` | `TemplateFragment` | — | A reusable Jinja2 block (`fragment_type`: system, nsfw, jailbreak, instruction, or context). `is_global` fragments are available to every template. |
| `TemplateFragment` | `template_fragments` | — | `PromptTemplate` (parent), `PromptFragment` (parent) | The **many-to-many join** carrying `position`, `ordinal`, and `depth`. Cascades on delete from either side. |
| `Preset` | `presets` | — | — | A named set of sampling parameters (`parameters` JSON). Referenced by `Chat` and `Profile`. |
| `Profile` | `profiles` | — | `PromptTemplate`, `Preset`, `Persona`, `ModelRegistry` (main + optional task model); all nullable references | A selectable bundle of references applied to a chat. Has no child rows. `source` and `source_filename` record where an imported profile came from. |

### Knowledge & RAG

| Entity | Table | Owns | References | Notes |
|--------|-------|------|-----------|-------|
| `DataBankEntry` | `data_bank_entries` | — | `Character` (parent) or `Chat` (parent) | User-managed knowledge. `scope` (global, character, or chat) determines which parent (if any) it references. |
| `Embedding` | `embeddings` | — | `Chat` (**cascade**, nullable), `DataBankEntry` (**cascade**, nullable) | A `Vector(768)` chunk. Stores `chat_id` and `data_bank_entry_id` FKs (both `ON DELETE CASCADE`), a **polymorphic** `source_type` and `source_id` discriminator, and a `content_hash` for deduplication (see §5). |

### Observability

`LlmAuditLog`, `HttpLog`, and `ErrorLog` are write-only log tables with one row per LLM
call, HTTP request, and unhandled error. `LlmAuditLog` keeps a nullable `chat_id` reference
(`ON DELETE SET NULL`) so audit rows remain after their chat is deleted. The other two have
no foreign keys. Middleware and the audit writer insert into these tables, and only the
[admin log endpoints](/api/system) read from them.

## 5. Two entities that break the rules on purpose

Two parts of the schema intentionally differ from the standard parent-child pattern.

**`Embedding` is a rebuildable index.** Each row stores a vector along with `source_type`
(`message` or `data_bank`) and `source_id` to identify the source record. Retrieval matches
on that polymorphic discriminator, and `content_hash` prevents re-embedding unchanged text.
Each row also carries two foreign keys (`chat_id` referencing `chats` and
`data_bank_entry_id` referencing `data_bank_entries`, both `ON DELETE CASCADE`), so
deleting a chat or data-bank entry (directly or via its parent character) removes its
embeddings in the database without manual cleanup in the service layer
(`DataBankService.delete` only deletes the entry). Because embeddings can be regenerated
from source records, the RAG index can be dropped and rebuilt safely. The vector dimension
is fixed at 768 to match the embedding model, since the VectorChord index requires a
fixed-dimension column.

**The audit logs are write-only.** Nothing in the schema references them. The only foreign
key they hold (`LlmAuditLog.chat_id`) uses `ON DELETE SET NULL` so deleting a chat leaves
the audit trail of its LLM calls intact.

## Related reading

- [Persistence Layer](/architecture/backend/persistence): how entities are stored, queried,
  and migrated (base model, repositories, async/sync split, and Alembic).
- [Project Structure](/architecture/backend/project-structure): the vertical slices
  implementing each domain.
- [API Reference](/api/): the endpoints that create, read, and modify these entities.
