"""Generate the Italian A4 guide from manager/ with reportlab and Noto Sans."""

import tomllib
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

version = tomllib.loads(Path("pyproject.toml").read_text())["project"]["version"]
W, H = A4
for f, n in [("r", "Regular"), ("b", "Bold")]:
    fm.registerFont(TTFont(f, f"/usr/share/fonts/truetype/noto/NotoSans-{n}.ttf"))
pdf = Canvas("docs/Revival-OS-Manager-IT.pdf", pagesize=A4, lang="it-IT")
pdf.setTitle("Revival OS Manager " + version + " | Guida pratica al TS-419P+")
pdf.setAuthor("Revival OS")
pdf.setCreator("Revival OS Manager")
pdf.setSubject("Guida al catalogo, alla preparazione e al ripristino del TS-419P+")
dark = "#10303C"
green = "#006D64"
mint = "#B0F3DB"
grey = "#496371"
white = "#FFFFFF"
base = "https://github.com/LoreXaI/Revival-OS/"
tree = base + "blob/manager-v" + version + "/"
release = base + "releases/tag/manager-v" + version
download = base + "releases/download/manager-v" + version + "/"
flows = tree + "wiki/docs/flows/"


def box(x, y, w, h, col, rad=0):
    pdf.setFillColor(HexColor(col))
    pdf.roundRect(x, H - y - h, w, h, rad, fill=1, stroke=0)


def txt(x, y, s, size=10, font="r", col=dark):
    pdf.setFillColor(HexColor(col))
    pdf.setFont(font, size)
    pdf.drawString(x, H - y, s)
    assert x + fm.stringWidth(s, font, size) < W - 12, s


def para(x, y, s, w, size=10.6, lead=15, col=grey):
    for line in simpleSplit(s, "r", size, w):
        txt(x, y, line, size, "r", col)
        y += lead
    return y


def snap(name, rect, y, w=509):
    x0, y0, sw, sh = rect
    x = (W - w) / 2
    k = w / sw
    box(x - 1, y - 1, w + 2, sh * k + 2, "#C6D9D9", 3)
    pdf.saveState()
    p = pdf.beginPath()
    p.rect(x, H - y - sh * k, w, sh * k)
    pdf.clipPath(p, stroke=0)
    pdf.drawImage(
        "docs/screenshots/" + name + ".png",
        x - x0 * k,
        H - y - (860 - y0) * k,
        width=1280 * k,
        height=860 * k,
    )
    pdf.restoreState()


def link(x, y, label, url, col=green):
    txt(x, y, label, 9.5, "b", col)
    w = fm.stringWidth(label, "b", 9.5)
    box(x, y + 3, w, 0.55, col)
    rect = (x, H - y - 5, x + w, H - y + 12)
    if url.startswith("#"):
        pdf.linkRect("", url[1:], rect, relative=0, thickness=0)
    else:
        pdf.linkURL(url, rect, relative=0, thickness=0)


def mark(n, title):
    pdf.bookmarkPage(str(n))
    pdf.addOutlineEntry(title, str(n))


mark(1, "Guida pratica")
box(0, 0, W, H, dark)
box(43, 38, 33, 5, mint)
txt(
    43,
    74,
    "REVIVAL OS    /    GUIDE DESKTOP                                       TS-419P+     •     IT",
    10,
    "b",
    mint,
)
txt(41, 134, "Revival OS Manager", 44, "b", white)
txt(
    43,
    166,
    "Guida pratica   /   Anteprima " + version + "   /   Dicembre 2026",
    14,
    "r",
    mint,
)
snap("hardware", (0, 0, 1280, 828), 196)
txt(43, 571, "Da dove vuoi iniziare?", 18, "b", white)
titles = [
    "Installare il Manager",
    "Identificare il NAS",
    "Scegliere la versione",
    "Preparare USB e chiavi",
    "Passare da QTS a Revival",
    "Aggiornare Revival",
    "Gestire le applicazioni",
    "Recuperare il sistema",
]
for i, t in enumerate(titles):
    link(
        43 + i // 4 * 263,
        609 + i % 4 * 32,
        f"{i + 2:02}     " + t,
        "#" + str(i + 2),
        mint,
    )
box(43, 742, 509, 1, "#42636B")
para(
    43,
    770,
    "Il Manager prepara e verifica file sul PC. La dashboard amministra il NAS. La spunta in Panoramica documenta il collaudo del progetto sul TS-419P+.",
    505,
    11,
    17,
    white,
)
pdf.showPage()


def page(n, subtitle, shot, rect, rows, alert, links):
    t = titles[n - 2]
    mark(n, t)
    txt(43, 40, "REVIVAL OS    /    MANAGER     " + version, 9, "b", green)
    link(486, 40, "Indice   /   01", "#1")
    box(43, 56, 509, 1, "#C8DBDE")
    txt(43, 97, f"{n:02}", 25, "b", green)
    txt(96, 97, t, 25, "b")
    txt(43, 126, subtitle, 11, "r", grey)
    img_h = rect[3] * 509 / rect[2]
    snap(shot, rect, 148)
    y = 148 + img_h + 29
    for j, (a, b) in enumerate(rows):
        box(43, y - 13, 22, 22, "#DEF3ED", 6)
        txt(51, y + 2, str(j + 1), 10, "b", green)
        txt(77, y + 1, a, 12, "b")
        y = para(77, y + 19, b, 473) + 15
    print(n, round(y))
    assert y < 704
    box(43, 699, 509, 68, "#FFF2D8", 7)
    txt(57, 719, alert[0], 10, "b", "#884004")
    assert para(57, 736, alert[1], 478, 9.6, 13, "#6F420E") < 775
    for x, (a, b) in zip([43, 229, 430], links):
        link(x, 796, a, b)
    txt(43, 824, "QNAP TS-419P+     /     Guida pratica in italiano", 8, "r", grey)
    txt(513, 824, f"{n:02} / 09", 8, "b", green)
    pdf.showPage()


page(
    2,
    "Scegli il pacchetto per il PC. Puoi iniziare anche con il NAS spento.",
    "settings",
    (260, 152, 1000, 372),
    [
        (
            "Verifica il file scaricato",
            "Scarica anche SHA256SUMS. In PowerShell usa Get-FileHash seguito dal percorso del file. Su Ubuntu usa sha256sum seguito dal percorso. Confronta tutte le cifre della riga corrispondente. Se differiscono, elimina il download.",
        ),
        (
            "Windows x64   /   RevivalManager-Setup.exe",
            "Installa per il tuo utente e apri il Manager da Start. Python e Qt sono inclusi. Per assemblare, apri Impostazioni e premi Controlla ambiente. Se necessario autorizza Attiva WSL 2 con privilegi amministrativi e riavvia Windows.",
        ),
        (
            "Windows   /   Completa la configurazione Linux",
            "Con Internet e virtualizzazione attivi, rinnova il consenso e scegli Configura Linux. Riserva almeno 4 GiB per importare Revival-Manager, oltre allo spazio di lavoro. Ricontrolla l’ambiente. Se il PC è gestito, rivolgiti all’amministratore.",
        ),
        (
            "Ubuntu 26.04 x86-64   /   Pacchetto .deb",
            "Apri il pacchetto nel gestore software e includi le dipendenze consigliate. Avvia il Manager come utente normale. In Panoramica scegli Controlla ambiente e apri i dettagli per identificare gli strumenti mancanti.",
        ),
    ],
    (
        "Prima di aprire il programma",
        "Il setup Windows è privo di firma Authenticode. Il digest controlla i byte. Verifica anche l’origine e rispetta gli avvisi del sistema. Il percorso WSL resta in prova.",
    ),
    [
        ("Windows x64 · EXE", download + "RevivalManager-Setup.exe"),
        ("Ubuntu · DEB", download + f"revival-manager_{version}_amd64.deb"),
        ("SHA256SUMS", download + "SHA256SUMS"),
    ],
)
page(
    3,
    "Tieni a portata di mano l’etichetta del NAS e l’elenco dispositivi del router.",
    "inventory",
    (181, 185, 918, 502),
    [
        (
            "Inizia da Aggiungi NAS",
            "Premi Cerca in rete sul PC collegato alla stessa rete locale. Il Manager raccoglie gli annunci Bonjour compatibili. Un QNAP o un sistema Revival può restare invisibile se il servizio è assente o la rete filtra gli annunci.",
        ),
        (
            "Se non compare, usa il router",
            "Confronta il MAC della porta collegata con l’elenco dei client. Copia l’IPv4 privato, ad esempio 192.168.1.40. Verifica TS-419P+ compreso il segno +, sistema e versione nella schermata informazioni del NAS.",
        ),
        (
            "Scegli Salva sul PC",
            "La registrazione è locale. Per leggere stato del RAID, dischi e versione attuale apri la dashboard del dispositivo. Se cambia indirizzo aggiorna la scheda.",
        ),
    ],
    (
        "Se hai più NAS",
        "Un nome di rete può essere duplicato. Fermati se modello, MAC e indirizzo indicano dispositivi diversi. Non pubblicare identificativi o schermate personali.",
    ),
    [
        ("Collaudo hardware", tree + "docs/evidence/v1.90/README.md"),
        ("Dashboard", tree + "wiki/docs/domains/dashboard.md"),
    ],
)
page(
    4,
    "Apri Aggiornamenti, scegli Revival OS oppure Manager e premi Cerca versioni.",
    "catalog",
    (260, 211, 997, 338),
    [
        (
            "Scegli il canale in base al tuo obiettivo",
            "Stabili elenca le release definitive. Ultima pubblicata mostra la più recente, incluse le anteprime. Sperimentali filtra le anteprime. Archivio mostra lo storico. Se il canale è vuoto, prova Archivio. Il Manager 0.2.0 è in Sperimentali.",
        ),
        (
            "Controlla versione, contenuto e note",
            "La 1.90 offre sorgenti e strumenti. Il template pronto per la procedura standard appartiene alla Preview 2 della RC25. Abbina sempre kit, sorgenti e profilo della stessa versione. Consulta Note di rilascio prima di decidere.",
        ),
        (
            "Premi Scarica e verifica",
            "Scegli una cartella privata. Il Manager confronta le impronte incluse e crea una sottocartella. Apri download mostra il risultato. Le versioni prive di impronte si consultano su GitHub. I file scaricati restano sul PC.",
        ),
        (
            "Se dovrai lavorare senza rete",
            "Scarica prima tutto ciò che serve. In Impostazioni attiva Offline e prova Leggi cache. Se manca un file, torna online e ripeti. Conserva una copia separata per il recupero. Il Catalogo di prova contiene solo esempi.",
        ),
    ],
    (
        "Per chi compila la 1.90",
        "Build da sorgenti apre Sviluppatore. Prevedi rete e almeno 12 GiB. La base Buildroot richiede ulteriori componenti per ottenere il sistema integrato.",
    ),
    [
        ("Stabile 1.90", base + "releases/tag/v1.90"),
        ("Kit RC25 · Preview 2", base + "releases/tag/v1.0-rc25-preview.2"),
        ("Compilazione", tree + "docs/releasing.md"),
    ],
)
page(
    5,
    "Prima installazione con un kit standard compatibile, sul PC del proprietario.",
    "identity",
    (265, 278, 995, 480),
    [
        (
            "Apri Usa questo kit oppure Build e firma",
            "Scegli Prima installazione. Per una copia locale indica la cartella con kit.json e i due archivi corrispondenti. Prosegui con Continua solo se la fonte è affidabile.",
        ),
        (
            "Conferma identità e capacità",
            "Usa un nome breve e stabile. Verifica pannello e scheda prima di scegliere A125. Inserisci i MAC in ordine fisico LAN 1 e LAN 2. Collega una sola USB, premi Rileva USB e confronta modello, seriale e capacità. Se hai dubbi, fermati.",
        ),
        (
            "Proteggi le chiavi e avvia la preparazione",
            "Crea nuove chiavi solo al primo utilizzo. Scegli una passphrase di almeno 12 caratteri e una destinazione privata con spazio pari alla USB più 2 GiB. Autorizza il kit, che avrà accesso temporaneo alle chiavi. Apri ultima cartella.",
        ),
    ],
    (
        "Conserva l’identità del NAS",
        "Salva device.vault, la chiave amministrativa administrator e il nome scelto in una copia protetta. Custodisci la passphrase separatamente. Non inviare mai questi file.",
    ),
    [
        ("Preparazione e firma", tree + "manager/docs/kit.md"),
        ("Prima installazione", "#6"),
        ("Aggiornamento", "#7"),
    ],
)
page(
    6,
    "Segui le quattro tappe in Prima installazione. La guida lascia il NAS invariato.",
    "install",
    (258, 71, 1008, 467),
    [
        (
            "Prepara il ritorno a QTS",
            "Conferma versione QTS e layout di avvio. Salva dati SATA e configurazione su un altro supporto e prova il ripristino di un file. Prepara un secondo PC con la guida QNAP offline. Il banco di primo avvio partiva da QTS 4.0.1.",
        ),
        (
            "Controlla i risultati sul PC",
            "Apri output/report.json. Trovi l’immagine in output/usb/usb.img e la coppia kernel e RootFS1 in output/rescue/. La GUI crea un file. La scrittura e la rilettura fisica della USB richiedono la procedura dedicata.",
        ),
        (
            "Passa alla procedura tecnica solo con le verifiche pronte",
            "Confronta due copie indipendenti della memoria NOR e la mappa MTD. Fai verificare da un tecnico la coppia di avvio, i moduli e la rilettura prima del riavvio. Verifica avvio, accesso e soccorso prima di adottare i volumi dati.",
        ),
    ],
    (
        "Quando fermarsi",
        "Non caricare file Revival nel pannello QTS. Se manca un backup, una verifica o il percorso di recupero, conserva i file sul PC e rinvia l’intervento.",
    ),
    [
        ("Procedura da QTS", flows + "first-install.md"),
        ("Verifiche del kit", tree + "kit/README.md"),
        (
            "Guida QNAP",
            "https://www.qnap.com/en/how-to/faq/article/nas-recovery-guide-for-legacy-arm-based-nas",
        ),
    ],
)
page(
    7,
    "Percorso per un sistema Revival avviabile e un kit di aggiornamento compatibile.",
    "update",
    (258, 274, 1008, 387),
    [
        (
            "Acquisisci una copia offline della USB in servizio",
            "Pianifica il fermo, salva lo stato persistente e arresta ordinatamente il NAS. A sistema spento usa uno strumento di acquisizione per copiare l’intera USB in un file. Conserva l’originale. Rimetti la USB prima di riaccendere il NAS.",
        ),
        (
            "Sul PC scegli Aggiornamenti e Prepara aggiornamento",
            "Seleziona il kit della versione di destinazione. Inserisci il nome originale, il pannello e la copia completa. Usa device.vault e passphrase già associati. Il kit ricava la root per il ritorno alla versione precedente e controlla le chiavi.",
        ),
        (
            "Nella dashboard apri Sistema › Aggiornamenti e pacchetti",
            "In Aggiorna il sistema seleziona output/signed/system-update.swu. Controlla versione e impronta. Premi Verifica l’immagine di sistema. Solo dopo conferma scegli Riavvia in manutenzione. Mantieni alimentazione e supporto collegati.",
        ),
        (
            "Dopo il riavvio",
            "Controlla versione ed esito del primo avvio, accesso, stato persistente, RAID, volumi e servizi. Conserva il rollback fino alla conferma di tutti i controlli.",
        ),
    ],
    (
        "Se la firma o l’identità non corrispondono",
        "Controlla il vault e l’immagine dello stesso NAS. Non creare chiavi sostitutive. La prova RC25 verso 1.90 ha usato una candidata specifica del banco.",
    ),
    [
        ("Procedura residente", flows + "update-recovery.md"),
        ("Esito sul TS-419P+", tree + "docs/evidence/v1.90/README.md"),
        ("Ripristino", "#9"),
    ],
)
page(
    8,
    "Usa Pacchetti per la procedura e la dashboard per conoscere lo stato reale.",
    "packages",
    (257, 72, 1007, 442),
    [
        (
            "Individua il servizio interessato",
            "Scegli Procedura accanto ad aMule o ReadyMedia. Versione ignota indica che il PC non dispone dell’inventario aggiornato. Leggi nella dashboard la versione attiva e annota quella a cui potresti tornare.",
        ),
        (
            "Prepara un intervento circoscritto",
            "Controlla compatibilità con il sistema e dipendenze. Salva configurazione e dati applicativi. Termina le sessioni e ferma il servizio quando richiesto. Mantieni disponibile il pacchetto precedente.",
        ),
        (
            "Applica dalla dashboard e verifica",
            "Usa il gestore residente per verificare il pacchetto e la firma. Se accettato, attiva la versione e controlla il servizio. Prova la ripresa di una coda su aMule oppure apri un contenuto indicizzato da ReadyMedia.",
        ),
        (
            "Se il problema persiste",
            "Consulta i log del servizio. Se puoi, torna alla versione precedente e ricontrolla i dati.",
        ),
    ],
    (
        "Distingui i formati",
        "Un pacchetto applicativo segue il proprio percorso. Il bundle .swu riguarda la root di sistema. Evita un aggiornamento generale per correggere un singolo servizio.",
    ),
    [
        ("Aggiornamenti e pacchetti", flows + "update-recovery.md"),
        ("Integrazioni applicative", base + "tree/manager-v" + version + "/apps"),
    ],
)
page(
    9,
    "Apri Ripristino, scegli il sintomo e premi Verifica percorso prima di agire.",
    "recovery",
    (257, 154, 1007, 514),
    [
        (
            "Il sistema parte, ma la nuova versione ha problemi",
            "Controlla esito del primo avvio e disponibilità del rollback. Il ritorno alla root precedente riguarda p1. Conserva una copia separata dello stato p2 e dei dati SATA prima di procedere.",
        ),
        (
            "La USB è sospetta oppure il NAS non risponde",
            "Conserva l’originale. In Immagine di sistema sul PC scegli un file offline e inserisci lo SHA-256 atteso. Verifica immagine o Crea copia verificata lavorano su file. Il soccorso richiede kernel e RootFS1 funzionanti. Un timeout è inconcludente.",
        ),
        (
            "La preparazione si è interrotta",
            "Apri ultima cartella e controlla se sono già state create chiavi. Leggi Registro attività, usa Anteprima diagnostica e controlla il contenuto prima di Esporta JSON. Annota l’ora UTC e l’ultimo passaggio completato.",
        ),
    ],
    (
        "Nessun soccorso disponibile",
        "Controlla alimentazione e collegamenti. Per il ritorno a QTS consulta la guida QNAP indicata a pagina 6. Il ripristino del firmware non garantisce il recupero dei dati.",
    ),
    [
        ("Tornare a QTS", "#6"),
        ("Percorsi di recupero", flows + "update-recovery.md"),
        ("Supporto", base + "issues"),
    ],
)
pdf.save()
