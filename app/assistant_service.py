"""Read-only facts and navigation for the authenticated internal assistant."""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from unicodedata import combining, normalize

from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from .access import must_access
from .access_control import can, is_admin
from .approval_models import ApprovalRun, ApprovalStage
from .completeness import evaluate
from .document_passages import describe_location
from .document_search import search_visible_versions
from .internal_models import BusinessPartner, LaunchOperations, PartnerAlias
from .internal_service import visible_launches
from .models import Document, DocumentVersion, Folder

_REFERENCE = re.compile(r"\b[a-z0-9]+(?:[-_/][a-z0-9]+)+\b|\b[a-z]+\d{3,}\b")
_DOCUMENT_WORDS = re.compile(r"\b(document\w*|piece\w*|facture\w*|version\w*|fiche\w*|bon|pdf|xlsx|docx|excel|scan\w*|reception|certificat\w*|historique)\b")
_CONTROL_WORDS = re.compile(r"\b(control\w*|manqu\w*|valid\w*|approuv\w*|approbation\w*|complet\w*|bloqu\w*)\b")
_ORDER_WORDS = re.compile(r"\b(reference|commande\w*|lancement\w*|dossier\w*|statut\w*|etat|phase\w*|avancement|"
                          r"quantit\w*|article\w*|atelier\w*|livr(?:e|ee|es|ees)|date souhaitee)\b")
_ORDER_LIST = re.compile(r"\b(liste|lister|quelles|quels|affiche|montre|voir)\b.*\b(commandes|lancements|dossiers)\b")
_MEMORY_WORDS = re.compile(
    r"\b(memoire metier|historique (?:du fournisseur|du client|de l.atelier|avec)|retours? d.experience|incidents?|recommandations?|"
    r"points? de vigilance|antecedents?)\b"
)
_COMMUNICATION_WORDS = re.compile(
    r"\b(emails?|e-mails?|courriels?|messages? envoyes?|communications?|messagerie|smtp)\b"
)
_MEMORY_PARTY = re.compile(r"\b(?:ce|cet|cette|le|la|du|des|les)\s+(fournisseur|atelier|client)s?\b")
_COLLECTIVE_PROBLEMS = re.compile(
    r"\b(?:problemes?|difficultes?|incidents?|retards?|non.conformites?)\b.*"
    r"\b(?:les|des|nos|differents|plusieurs)\s+(?:differents?\s+)?(fournisseurs|clients|ateliers)\b"
)
_MEMORY_CATEGORIES = {
    "qualite": r"qualite|non.conformites?",
    "retard": r"retards?",
    "documentaire": r"problemes? documentaires?",
    "incident": r"incidents?",
}
_TOPICS = {
    "memory": ("Mémoire métier", _MEMORY_WORDS),
    "overview": ("Commandes et avancement", _ORDER_WORDS),
    "completeness": ("Pièces manquantes et validations", _CONTROL_WORDS),
    "documents": ("Documents et versions", _DOCUMENT_WORDS),
    "communications": ("Communications email", _COMMUNICATION_WORDS),
    "anomalies": ("Anomalies à examiner", re.compile(r"\b(anomal\w*|ecart\w*|incoher\w*|alert\w*|correct\w*)\b")),
    "priorities": ("Priorités métier", re.compile(r"\b(priorit\w*|urgen\w*|retard\w*|echeanc\w*|d.abord|actions? a)\b")),
}
_COMPARE = re.compile(r"\b(compar\w*|differences?|ecarts? entre|versus|vs)\b")
_DEMO_PAIR = re.compile(r"\b(?:dossiers|commandes|demos) ([a-e])\s+(?:et|avec|versus|vs)\s+([a-e])\b")
_STEPS = re.compile(r"\b(que faire|quoi faire|etapes?|comment (?:traiter|agir|corriger|resoudre)|actions? a (?:faire|mener))\b")
_ALL = re.compile(r"\b(analyse\w*|bilan|synthese|resume|point complet|etat des lieux)\b")
_CLAUSES = re.compile(r"[?;\n]+|\.\s+|(?:,\s*|\s+(?:et|puis)\s+)(?=(?:que\b|quel\w*|comment|"
                      r"ou\s+(?:puis|trouv|depos)|compar|liste|identifie|explique|donne|montre|detail|indique|retrouv))")
_STOP_WORDS = set(
    "quel quels quelle quelles comment peux pouvez peut puis est sont sur pour avec dans mes ses des les une "
    "moi cette celui leur ils elles document documents piece pieces commande commandes dossier dossiers "
    "lancement lancements version versions ancienne anciennes anciens anterieure anterieures historique "
    "revision revisions cherche chercher recherche retrouve retrouver trouve trouver "
    "liste lister donne donner voir affiche afficher dernier derniers derniere dernieres disponible disponibles "
    "actuel actuelle actuels actuelles concernant veuillez toute tous pouvez vous existe existent fictif fictive "
    "dans lequel laquelle documentaires contient obtenir pourrions explique indique etape manquante present "
    "presente presents presentes montre montrant parle parlent mentionne mentionnent".split()
)
_REQUIREMENT_STATUS = {
    "missing": "la pièce « {title} » est manquante",
    "pending_validation": "la validation documentaire de « {title} » est en attente",
    "to_verify": "l’identification de « {title} » reste à vérifier",
    "incompatible": "la pièce « {title} » est incompatible",
}


@dataclass(frozen=True)
class Fact:
    label: str
    text: str
    launch_id: str | None
    area: str | None = None
    folder: str | None = None
    document_id: str | None = None
    destination: str | None = None
    heading: str | None = None
    status: str | None = None
    detail: str | None = None
    order: dict | None = None
    note_id: str | None = None
    partner_id: str | None = None
    version_id: str | None = None
    location: dict | None = None

    def citation(self, identifier: str) -> dict:
        return {"id": identifier, "label": self.label, "launch_id": self.launch_id,
                "area": self.area, "folder": self.folder, "document_id": self.document_id,
                "destination": self.destination, **({"note_id": self.note_id} if self.note_id else {}),
                **({"partner_id": self.partner_id} if self.partner_id else {}),
                **({"version_id": self.version_id, "location": self.location} if self.version_id else {})}


@dataclass(frozen=True)
class Section:
    title: str
    facts: list[Fact]
    ordered: bool = False
    note: str | None = None
    comparison: bool = False


@dataclass(frozen=True)
class Conversation:
    launches: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()
    terms: tuple[str, ...] = ()
    listed_launches: tuple[str, ...] = ()


@dataclass(frozen=True)
class Retrieval:
    sections: list[Section]
    context: Conversation
    clarification: str | None = None


def fold(value: str) -> str:
    return "".join(char for char in normalize("NFKD", value.casefold()) if not combining(char))


def is_procedure(question: str) -> bool:
    phrase = fold(question).strip()
    return bool(re.match(
        r"^(?:ou|comment)\s+(?:puis-je\s+)?(?:deposer|classer|ajouter|importer|creer|configurer|verifier|"
        r"retrouver\s+une\s+piece)\b|^expliquer le statut d.un dossier$|"
        r"^quelles sont les regles de classement", phrase
    ))


def partner_directory(db, user, party_type: str, context: Conversation) -> Retrieval:
    from .business_memory_routes import partners

    rows = partners(party_type=party_type, user=user, db=db)
    facts = [Fact(row["name"], f'{row["name"]} · {row["party_type"].capitalize()}'
                  + (f' · {row["business_reference"]}' if row["business_reference"] else ""),
                  None, partner_id=row["id"]) for row in rows[:20]]
    note = "Aucun partenaire consultable." if not facts else None
    if len(rows) > len(facts):
        note = "Les 20 premiers résultats sont affichés. Consultez la mémoire métier pour rechercher les autres."
    return Retrieval([Section("Partenaires", facts, ordered=True, note=note)], context)


def retrieve(db, user, question: str, launch_id: str | None, context: Conversation, *, include_procedures: bool = True, semantic=None) -> Retrieval:
    phrase = fold(question).replace("’", "'")
    launches = visible_launches(db, user)
    allowed = {row.id: row for row in launches}
    named = {}
    used = set()
    pair = _DEMO_PAIR.search(phrase)
    demo_codes = set()
    for launch in launches:
        values = [fold(v) for v in (launch.order_ref, launch.orli_ref, launch.name) if v]
        demo_alias = re.match(r"^demo ([a-e])\b", fold(launch.name))
        if demo_alias and (launch.order_ref or "").startswith("FR-DEMO-"):
            values.extend(f"{prefix} {demo_alias[1]}" for prefix in ("demo", "dossier", "commande"))
            demo_codes.add(demo_alias[1])
        hits = {value: match.start() for value in values
                if (match := re.search(r"(?<!\w)" + re.escape(value) + r"(?!\w)", phrase))}
        if hits:
            named[launch.id] = min(hits.values())
            used.update(hits)
        if pair and demo_alias and (launch.order_ref or "").startswith("FR-DEMO-"):
            for group in (1, 2):
                if demo_alias[1] == pair[group]:
                    named[launch.id] = pair.start(group)
                    used.add(pair[0])

    clauses = [clause.strip() for clause in _CLAUSES.split(phrase) if clause.strip()]
    procedures = [clause for clause in clauses if is_procedure(clause)]
    business = [clause for clause in clauses if clause not in procedures]
    if not include_procedures and procedures and not business:
        return Retrieval([], context)
    topics = {topic for clause in business for topic in clause_topics(clause)}
    if topics == {"memory", "overview"} and not re.search(
        r"\b(statut|avancement|quantite|phase|date souhaitee)\b", phrase
    ):
        topics.discard("overview")
    if _COLLECTIVE_PROBLEMS.search(phrase):
        topics.add("memory")
    compare = bool(_COMPARE.search(phrase)) or len(named) >= 2
    complete = bool(_ALL.search(phrase))
    steps = bool(_STEPS.search(phrase))
    unknown_order = any(
        re.search(r"\d", ref) and ref not in used
        and (ref.startswith("fr-demo-") or compare or ("overview" in topics and "documents" not in topics)
             or re.search(r"\b(?:commande|lancement|dossier)\s+(?:n[°o]\s*)?" + re.escape(ref), phrase))
        for ref in _REFERENCE.findall(phrase)
    ) or any(alias not in used for alias in re.findall(r"\b(?:demo|dossier|commande) [a-e](?=\b(?:\s*(?:\?|,|;|et\b|avec\b|$)))", phrase))
    if unknown_order or pair and not set(pair.groups()) <= demo_codes:
        return Retrieval([], Conversation(), "Une référence ne correspond à aucune commande consultable. Vérifiez les références.")
    if launch_id:
        must_access(db, user, launch_id)
    selected = sorted(named, key=named.get) or ([launch_id] if launch_id else list(context.launches))
    ordinal = re.search(r"\b(?:le|la)\s+(premier|premiere|second|seconde|deuxieme|troisieme)\b", phrase)
    ordinal_scope = context.launches if len(context.launches) > 1 else context.listed_launches or context.launches
    if ordinal and not (named or compare) and ordinal_scope:
        selected = list(ordinal_scope)
        position = {"premier": 0, "premiere": 0, "second": 1, "seconde": 1, "deuxieme": 1, "troisieme": 2}[ordinal[1]]
        if position >= len(selected):
            return Retrieval([], context, "Cette position ne correspond à aucune commande de la conversation.")
        selected = [selected[position]]
    if compare and len(named) == 1 and len(context.launches) == 1 and context.launches[0] != selected[0]:
        selected = [context.launches[0], *selected]
    if len(selected) > 3:
        return Retrieval([], Conversation(), "Indiquez jusqu’à trois commandes à examiner ensemble.")
    if any(item not in allowed for item in selected):
        return Retrieval([], Conversation(), "Le dossier de la conversation n’est plus consultable. Indiquez une référence accessible.")
    if compare and len(selected) < 2:
        return Retrieval([], context, "Indiquez au moins deux références de commandes consultables pour les comparer.")
    focus = [allowed[item] for item in selected]

    status_match = re.search(r"\b(en attentes?|a completer|en cours|en validation|cloture(?:e|s|es)?)\b", phrase)
    status_topics = {"overview"}
    if status_match and status_match[1] == "en validation" and not re.search(
        r"\b(pieces?|documents?|approbations?)\b", phrase
    ):
        status_topics.add("completeness")
    if status_match and topics <= status_topics and not procedures and not compare:
        value = status_match[1]
        if value.startswith("en attente"):
            statuses = {"a completer", "en validation", "en attente"}
            label = "À compléter ou en validation"
        else:
            status = "cloture" if value.startswith("cloture") else value
            statuses = {status}
            label = value.capitalize()
        reuse_list = bool(context.listed_launches and not focus and not _ORDER_LIST.search(phrase))
        scope = focus or launches
        if reuse_list:
            scope = [allowed[item] for item in context.listed_launches if item in allowed]
        matching = [row for row in scope if re.sub(r"^cloture[es]*$", "cloture", fold(row.status)) in statuses]
        shown = matching[:5]
        facts = [order_fact(db, row, include_operations=True) for row in shown]
        count = len(matching)
        note = f"{count} sur {len(scope)} commandes consultables correspondent. Critère : {label}."
        if count > len(shown):
            note += " Les cinq premières sont affichées."
        # Keep the previous list when filtering so a second filter can revisit it.
        listed = context.listed_launches if reuse_list else tuple(row.id for row in shown)
        return Retrieval([Section("Commandes par statut", facts, ordered=True, note=note)],
                         replace(context, listed_launches=listed))

    if compare or (complete and "memory" not in topics):
        topics.update(("overview", "completeness", "anomalies", "priorities"))
    if not topics and not procedures and focus:
        topics.update(context.topics or ("overview",))
    if steps and focus and not (topics - {"overview"}):
        topics.update(("completeness", "anomalies", "priorities"))
    # A reference in a document question is scope, not a second request to list orders.
    if not (compare or complete) and "overview" in topics and len(topics) > 1 and not re.search(
        r"\b(reference|statut|etat|avancement|quantit\w*|phase|article\w*|atelier\w*|livr(?:e|ee|es|ees)|date souhaitee)\b", phrase
    ):
        topics.discard("overview")
    if not focus and "completeness" in topics and "memory" not in topics:
        return Retrieval([], context, "Indiquez la référence de la commande pour vérifier ses contrôles, pièces et validations.")
    if not focus and topics == {"overview"} and not _ORDER_LIST.search(phrase):
        return Retrieval([], context, "Indiquez la référence de la commande ou ouvrez son dossier.")
    if not focus and topics - {"memory", "communications"} and not launches:
        return Retrieval([], context, "Aucune commande consultable.")
    if not topics and not procedures:
        return Retrieval([], context)

    history = bool(re.search(r"\b(historique|anciennes? versions?|versions? (?:anciennes?|anterieures?))\b", phrase))
    terms = document_terms(business, used) if "documents" in topics else ()
    if "documents" in topics and not terms and not named:
        terms = context.terms
    scoped = focus or (launches[:8] if topics & {"anomalies", "priorities"} else launches)
    folders = db.scalars(select(Folder).where(Folder.launch_id.in_([row.id for row in scoped]))).all()
    readable = {row.id: [] for row in scoped}
    for folder in folders:
        if can(user, "document.read", folder.slug, folder.launch_id):
            readable[folder.launch_id].append(folder)
    sections = assemble_sections(db, user, focus, scoped, readable, topics, terms, len(focus) > 1,
                                 history=history, semantic=semantic)
    if "memory" in topics:
        sections.append(memory_section(db, user, phrase, focus, restrict_to_launches=bool(named)))
    if "communications" in topics:
        sections.append(communications_section(db, user, focus))
    if procedures and include_procedures:
        from .workspace_routes import GuideRequest, guide
        for clause in procedures[:3]:
            local = guide(GuideRequest(question=clause[:500], launch_id=selected[0] if len(selected) == 1 else None), user, db)
            if local["destination"]:
                sections.append(Section("Guide local", [
                    Fact(local["title"], local["answer"], local["launch_id"], local["area"],
                         local["folder"], destination=local["destination"])
                ]))
            elif sections:
                sections.append(Section("Guide local", [], note=local["answer"]))
    if steps:
        instructions = next_steps(sections)
        if instructions:
            sections.append(Section("Étapes à suivre", instructions, ordered=True))
    listed = tuple(fact.launch_id for section in sections
                   if section.title == _TOPICS["overview"][0]
                   for fact in section.facts if fact.launch_id)
    return Retrieval(sections, Conversation(tuple(selected), tuple(topic for topic in _TOPICS if topic in topics),
                                          terms, listed or context.listed_launches))


def memory_section(db, user, phrase: str, focus, *, restrict_to_launches: bool) -> Section:
    from .business_memory_routes import scoped_notes

    title = _TOPICS["memory"][0]
    party = _MEMORY_PARTY.search(phrase)
    collective = _COLLECTIVE_PROBLEMS.search(phrase)
    party_type = collective[1][:-1] if collective else party[1] if party else None
    notes = scoped_notes(db, user)
    visible_partners = {note.partner_id for note in notes if note.partner_id}
    partners = db.scalars(select(BusinessPartner).where(BusinessPartner.id.in_(visible_partners))).all()
    aliases = db.scalars(select(PartnerAlias).where(PartnerAlias.partner_id.in_(visible_partners))).all()
    names = [(p.id, name) for p in partners for name in (p.name, p.business_reference) if name]
    names.extend((alias.partner_id, alias.name) for alias in aliases)
    matches = set()
    for partner_id, name in names:
        key = fold(name).removeprefix("demo · ").strip()
        if key and re.search(r"(?<!\w)" + re.escape(key) + r"(?!\w)", phrase):
            matches.add(partner_id)
    if party_type:
        matches &= {p.id for p in partners if p.party_type == party_type}
    if len(matches) > 1:
        return Section(title, [], note="Plusieurs partenaires correspondent. Indiquez un nom ou une référence plus précise.")
    if not matches and not focus and not collective:
        return Section(title, [], note="Indiquez un partenaire identifiable ou la référence d’une commande consultable.")
    focus_ids = {launch.id for launch in focus}
    category = next((name for name, pattern in _MEMORY_CATEGORIES.items()
                     if re.search(r"\b(?:" + pattern + r")\b", phrase)), None)
    status = ("open" if re.search(r"\b(ouverts?|ouvertes?|en cours|non resolus?)\b", phrase)
              else "resolved" if re.search(r"\b(resolus?|resolues?|clotures?)\b", phrase) else None)
    recommendations = bool(re.search(r"\brecommandations?\b", phrase))
    selected = [note for note in notes
                if (note.partner_id in matches if matches else not focus_ids or note.launch_id in focus_ids)
                and (not collective or note.category not in {"retour", "recommandation"})
                and (not restrict_to_launches or note.launch_id in focus_ids)
                and (party_type is None or note.party_type == party_type)
                and (category is None or note.category == category)
                and (status is None or note.status == status)
                and (not recommendations or note.recommendation or note.category == "recommandation")]
    selected.sort(key=lambda note: (note.event_date or note.created_at.date(), note.created_at), reverse=True)
    if collective:
        groups = {}
        for note in selected:
            groups.setdefault(note.party_name, []).append(note)
        # Show at least one note per partner before adding older notes.
        displayed = [notes[index] for index in range(6) for notes in groups.values() if index < len(notes)][:6]
        summary = ", ".join(f"{name} ({len(notes)})" for name, notes in list(groups.items())[:6])
    else:
        displayed = selected[:6]
        summary = ""
    facts = []
    for note in displayed:
        day = note.event_date or note.created_at.date()
        state = "Résolu" if note.status == "resolved" else "Ouvert"
        label = f"{note.party_name} · {day:%d/%m/%Y}"
        detail = f"{label} · {note.category.capitalize()} · {state} · {note.importance.capitalize()}. {note.body}"
        if note.recommendation:
            detail += f" Recommandation : {note.recommendation}"
        facts.append(Fact(label, detail, note.launch_id, folder=note.folder_slug, note_id=note.id))
    note = (f"{len(selected)} note(s) correspondante(s), les six plus récentes au maximum."
            if facts else "Aucune note consultable ne correspond à ces critères.")
    if summary:
        note = f"{len(selected)} retours consultables chez {len(groups)} partenaires. Répartition : {summary}. Jusqu’à six notes affichées."
    # The existing renderer keeps ordered sections out of Gemini's input.
    return Section(title, facts, ordered=True, note=note)


def communications_section(db, user, focus) -> Section:
    """Expose l'historique sortant aux seuls administrateurs de la messagerie."""
    from .email_models import OutgoingEmail

    title = _TOPICS["communications"][0]
    if not is_admin(user):
        return Section(title, [], note="La messagerie n’est pas accessible avec vos habilitations.")
    query = select(OutgoingEmail)
    if focus:
        query = query.where(OutgoingEmail.launch_id.in_([launch.id for launch in focus]))
    rows = db.scalars(query.order_by(OutgoingEmail.created_at.desc(), OutgoingEmail.id).limit(6)).all()
    labels = {
        "accepted_smtp": "Accepté par le serveur SMTP (réception non prouvée)",
        "draft": "Brouillon", "pending": "En attente", "scheduled": "Planifié",
        "retry": "Nouvelle tentative prévue", "permanent_failure": "Échec permanent",
        "uncertain": "Résultat incertain", "canceled": "Annulé", "simulation": "Simulation",
    }
    facts = []
    for row in rows:
        state = labels.get(row.status, row.status.replace("_", " ").capitalize())
        day = row.created_at.strftime("%d/%m/%Y %H:%M")
        text = (f"{row.subject} · {day} · {state} · {row.recipient_count} destinataire(s). "
                f"Origine : {'automatique' if row.origin == 'automation' else 'manuelle'}.")
        facts.append(Fact(row.subject, text, row.launch_id, destination="messaging"))
    note = ("Jusqu’aux six communications les plus récentes. Une acceptation SMTP ne prouve ni la réception ni la lecture."
            if facts else "Aucune communication email ne correspond à ce périmètre.")
    return Section(title, facts, ordered=True, note=note)


def clause_topics(clause: str) -> set[str]:
    topics = {name for name, (_, pattern) in _TOPICS.items() if pattern.search(clause)}
    if {"documents", "completeness"} <= topics and not re.search(
        r"\b(retrouv\w*|list\w*|historique|version\w*|consult\w*|ouvr\w*|recherch\w*)\b", clause
    ):
        topics.discard("documents")
    return topics


def document_terms(clauses: list[str], used: set[str]) -> tuple[str, ...]:
    query = " ".join(clause for clause in clauses if "documents" in clause_topics(clause))
    for value in sorted(used, key=len, reverse=True):
        query = query.replace(value, " ")
    return tuple(dict.fromkeys(word for word in re.findall(r"\b[a-z0-9]{3,}\b", query)
                              if word not in _STOP_WORDS))[:8]


def assemble_sections(db, user, focus, scoped, readable, topics, terms, compare, *, history=False, semantic=None):
    sections = []
    controlled = {row.id: {f.slug for f in readable[row.id] if can(user, "controls.read", f.slug, row.id)}
                  for row in scoped}
    if "overview" in topics:
        rows = (focus or scoped)[:5]
        sections.append(Section("Comparaison des commandes" if compare else _TOPICS["overview"][0],
                                [order_fact(db, row, include_operations=True) for row in rows],
                                note=None if focus else "Jusqu’à cinq commandes consultables récemment mises à jour.",
                                comparison=compare))
    if "completeness" in topics:
        common = set.intersection(*(controlled[row.id] for row in focus)) if compare else None
        if compare:
            scope = ", ".join(sorted(common)) if common else "aucun sous-dossier commun"
            sections.append(Section("Périmètre de comparaison", [], note=f"Contrôles comparés sur les sous-dossiers communs consultables : {scope}."))
        for row in focus:
            allowed = common if compare else controlled[row.id]
            facts = control_facts(db, user, row, allowed,
                                  [folder.id for folder in readable[row.id] if folder.slug in allowed]) if allowed else []
            title = _TOPICS["completeness"][0]
            if facts:
                note = "Contrôles limités aux sous-dossiers autorisés. Jusqu’à quatre pièces et quatre circuits à traiter."
            elif compare:
                note = "Aucun sous-dossier commun avec droit de lecture des contrôles."
            else:
                note = "Vous n’avez pas accès aux contrôles de cette commande."
            sections.append(Section(f"{title} · {row.order_ref or row.name}" if compare else title, facts, note=note))
    if "documents" in topics:
        for batch in ([row] for row in focus) if compare else [scoped]:
            folder_ids = [folder.id for row in batch for folder in readable[row.id]]
            rows = search_visible_versions(db, folder_ids, list(terms), limit=4, history=history, semantic=semantic)
            facts = []
            for row in rows:
                label = f"{row['title']} · v{row['version']}"
                if history:
                    label += " (courante)" if row["is_current"] else " (antérieure)"
                detail = f"{label}, sous-dossier {row['folder']}, commande {row['order_ref'] or 'sans référence'}."
                location = row["location"] or {}
                locator = describe_location(location)
                if locator:
                    label += f" · {locator}"
                    detail += f" {locator.capitalize()}."
                if row["excerpt"]:
                    reading = "Extrait OCR" if location.get("method", "").endswith("_ocr") else "Extrait indexé"
                    detail += f" {reading} : {row['excerpt']}"
                facts.append(Fact(label, detail, row["launch_id"], "documents", row["folder"], row["document_id"],
                                  version_id=row["version_id"], location=location))
            title = _TOPICS["documents"][0]
            if compare:
                title += f" · {batch[0].order_ref or batch[0].name}"
            if facts:
                qualification = "" if history else " courantes"
                note = f"Jusqu’à quatre versions{qualification} correspondantes."
            else:
                note = "Aucun résultat pour ces critères dans les documents consultables et les contenus déjà indexés."
            sections.append(Section(title, facts, note=note))
    if topics & {"anomalies", "priorities"}:
        priority_sections(db, user, focus, scoped, controlled, topics, sections)
    return sections


def priority_sections(db, user, focus, scoped, controlled, topics, sections):
    from .workspace_routes import build_priorities

    entries = []
    for row in scoped[:8]:
        if not controlled[row.id]:
            continue
        for item in build_priorities(user, db, row)["items"]:
            folder = item["folder"] or ("rose" if item["area"] == "mail" else None)
            if folder not in controlled[row.id]:
                continue
            label = row.order_ref or row.name
            severity = {"urgent": "Échéance dépassée", "high": "À traiter", "normal": "À suivre"}[item["priority"]]
            text = f"Commande {label} · {severity} · {item['title']}. {item['description']}"
            detail = f"Commande {label} · {item['description']}"
            if item["deadline"]:
                text += f" · Échéance : {item['deadline']}."
                detail += f" · Échéance : {item['deadline']}."
            area = "completeness" if item["kind"] in {"missing", "validation", "identification"} else item["area"]
            entries.append((item["rank"], item["deadline"] or "9999-12-31", item["kind"],
                            Fact(item["title"], text, row.id, area, folder,
                                 heading=item["title"], detail=detail,
                                 status="missing" if item["kind"] == "missing" else item["priority"])))
    entries.sort(key=lambda item: (item[0], item[1]))
    note = ("Résultats selon les droits propres à chaque commande sélectionnée." if focus
            else "Aperçu des huit commandes consultables les plus récemment mises à jour.")
    for topic in ("anomalies", "priorities"):
        if topic not in topics:
            continue
        relevant = [fact for _, _, kind, fact in entries if topic == "priorities" or
                    kind in {"identification", "impact", "correction", "quality", "excel", "ambiguity"}]
        message = note + (" Jusqu’à cinq éléments." if relevant else " Aucun élément consultable détecté.")
        sections.append(Section(_TOPICS[topic][0], relevant[:5], note=message))


def next_steps(sections: list[Section]) -> list[Fact]:
    instructions = {
        "completeness": "Ouvrez la complétude. Vérifiez l’exigence et la version courante, puis demandez le dépôt ou la validation à la personne habilitée.",
        "approvals": "Ouvrez le circuit d’approbation. Vérifiez l’étape active et sollicitez le valideur indiqué.",
        "quality": "Consultez les deux valeurs et leurs versions dans la rubrique Cohérence. Faites confirmer l’écart avant de corriger une pièce.",
        "workflow": "Ouvrez Versions et décisions. Vérifiez la version concernée et examinez son impact avant toute décision.",
        "mail": "Ouvrez Emails et engagements. Vérifiez l’échéance et le responsable affichés avant de relancer.",
        "documents": "Ouvrez la source et vérifiez la version courante avant de l’utiliser.",
    }
    steps = {}
    for section in sections:
        for fact in section.facts:
            if fact.area in instructions and fact.area not in steps and fact.label != "Contrôles de la commande":
                steps[fact.area] = replace(fact, text=instructions[fact.area])
    return list(steps.values())[:5]


def order_fact(db, launch, *, include_operations: bool) -> Fact:
    label = launch.order_ref or launch.name
    detail = f"{label} · {launch.name} · Statut du lancement : {launch.status}."
    operations = db.get(LaunchOperations, launch.id) if include_operations else None
    fields = {}
    if operations:
        for field, value in (("Article", operations.article), ("Quantité", operations.quantity),
                             ("Quantité lancée", operations.quantity_launched),
                             ("Quantité livrée", operations.quantity_delivered),
                             ("Atelier", operations.workshop), ("Date souhaitée", operations.desired_date)):
            if value is not None:
                detail += f" {field} : {value}."
                fields[field] = str(value)
    return Fact(f"Commande {label}", detail, launch.id,
                order={"reference": label, "name": launch.name, "status": launch.status, "fields": fields})


def control_facts(db, user, launch, permitted: set[str], folder_ids: list[str]) -> list[Fact]:
    order = f"Commande {launch.order_ref or launch.name}"
    report = evaluate(db, launch, user, lambda _user, action, slug=None: (
        slug in permitted if action == "document.read" else can(user, action, slug, launch.id)
    ))
    facts = []
    if report["visible_rules"]:
        missing = sum(row["due"] and row["status"] == "missing" for row in report["rows"])
        pending_validation = sum(row["due"] and row["status"] == "pending_validation" for row in report["rows"])
        facts.append(Fact("Synthèse de complétude",
                          f"{order} : {missing} pièce(s) exigible(s) manquante(s), "
                          f"{pending_validation} validation(s) documentaire(s) en attente.",
                          launch.id, "completeness"))
    for row in report["rows"]:
        status = _REQUIREMENT_STATUS.get(row["status"])
        if status and row["due"]:
            facts.append(Fact(f"Complétude · {row['title']}", f"{order} : {status.format(title=row['title'])}.",
                              launch.id, "completeness", row["folder"],
                              heading=row["title"], status=row["status"],
                              detail=f"{order} · Sous-dossier {row['folder']}"))
    latest = aliased(DocumentVersion)
    current = select(func.max(latest.number)).where(
        latest.document_id == Document.id, latest.deleted_at.is_(None)
    ).correlate(Document).scalar_subquery()
    pending = db.execute(
        select(Document.title, Folder.slug, ApprovalStage.name)
        .select_from(ApprovalRun)
        .join(DocumentVersion, DocumentVersion.id == ApprovalRun.document_version_id)
        .join(Document, Document.id == DocumentVersion.document_id)
        .join(Folder, Folder.id == Document.folder_id)
        .join(ApprovalStage, (ApprovalStage.template_id == ApprovalRun.template_id)
              & (ApprovalStage.position == ApprovalRun.current_position))
        .where(Folder.id.in_(folder_ids), Document.deleted_at.is_(None), DocumentVersion.deleted_at.is_(None),
               DocumentVersion.number == current, ApprovalRun.status == "pending")
        .order_by(ApprovalRun.started_at, ApprovalRun.id).limit(4)
    )
    approval_facts = [Fact(f"Approbation · {title}", f"{order} : étape d’approbation « {stage} » en attente pour « {title} ».",
                           launch.id, "approvals", folder) for title, folder, stage in pending]
    if not facts and not approval_facts:
        return [Fact("Contrôles de la commande",
                     f"{order} : aucune règle active de complétude consultable ni étape d’approbation en attente.",
                     launch.id, "completeness")]
    return [*facts[:5], *approval_facts]
