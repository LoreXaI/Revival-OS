"""Generate both A4 guides from manager/ with reportlab and Noto Sans."""

import tomllib
from pathlib import Path

from manual_en import TEXT as EN
from manual_it import TEXT as IT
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
dark = "#10303C"
green = "#006D64"
mint = "#B0F3DB"
grey = "#496371"
white = "#FFFFFF"
base = "https://github.com/LoreXaI/Revival-OS/"
tree = base + "blob/main/"
flows = tree + "wiki/docs/flows/"
docs = tree + "manager/docs/"
kit = docs + "kit.md"
notes = docs + "candidate-0.3.md"
recovery = flows + "update-recovery.md"
evidence = tree + "docs/evidence/v1.90/README.md"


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
        "docs/screenshots/" + name + suffix + ".png",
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


# Screenshot rectangles use the original 1280 × 860 logical coordinates.
pages = [
    (
        "settings",
        (260, 152, 1000, 372),
        "Installare il Manager",
        "Install Manager",
        [
            ("Download del progetto", "Project releases", base + "releases"),
            ("Prova WSL 2", "WSL 2 test", base + "actions/runs/49701251327"),
        ],
    ),
    (
        "inventory",
        (181, 185, 918, 502),
        "Identificare il NAS",
        "Identify your NAS",
        [
            ("Collaudo hardware", "Hardware trial", evidence),
            ("Dashboard", "Dashboard", tree + "wiki/docs/domains/dashboard.md"),
        ],
    ),
    (
        "catalog",
        (260, 147, 997, 350),
        "Scegliere la versione",
        "Choose a release",
        [
            ("Stabile 1.90", "Stable 1.90", base + "releases/tag/v1.90"),
            (
                "RC25 · Preview 2",
                "RC25 · Preview 2",
                base + "releases/tag/v1.0-rc25-preview.2",
            ),
        ],
    ),
    (
        "identity",
        (265, 278, 995, 480),
        "Preparare l’immagine USB",
        "Prepare a USB image",
        [
            ("Contratto del kit", "Kit contract", kit),
            ("Chiavi di firma", "Signing keys", "#6"),
        ],
    ),
    (
        "vault",
        (266, 285, 990, 478),
        "Proteggere le chiavi",
        "Protect your keys",
        [
            ("Vault e identità", "Vault and identity", kit),
            ("Prima installazione", "First installation", "#7"),
        ],
    ),
    (
        "install",
        (258, 71, 1008, 467),
        "Passare da QTS a Revival",
        "Move from QTS to Revival",
        [
            ("Procedura da QTS", "Migration from QTS", flows + "first-install.md"),
            (
                "Guida QNAP",
                "QNAP recovery guide",
                "https://www.qnap.com/en/how-to/faq/article/nas-recovery-guide-for-legacy-arm-based-nas",
            ),
        ],
    ),
    (
        "update",
        (258, 274, 1008, 387),
        "Firmare un aggiornamento",
        "Sign a system update",
        [
            ("Collaudo sul TS-419P+", "TS-419P+ trial", evidence),
            ("Verifica sul NAS", "Verify on NAS", "#9"),
        ],
    ),
    (
        "verify",
        (266, 328, 990, 414),
        "Verificare il sistema via HTTPS",
        "Verify an update over HTTPS",
        [
            ("Procedura residente", "On-device procedure", recovery),
            ("Prove e limiti", "Tests and scope", notes),
        ],
    ),
    (
        "declared-work",
        (266, 216, 990, 492),
        "Installare un’app via HTTPS",
        "Install an app over HTTPS",
        [
            ("Operazioni sul NAS", "NAS operations", notes),
            ("Verifica del certificato", "Certificate checks", "#9"),
        ],
    ),
    (
        "recovery",
        (257, 154, 1007, 514),
        "Recuperare il sistema",
        "Recover the system",
        [
            ("Percorsi di recupero", "Recovery paths", recovery),
            ("Supporto", "Support", base + "issues"),
        ],
    ),
    (
        "nas-activity",
        (266, 216, 990, 519),
        "Leggere le attività del NAS",
        "Read NAS activity",
        [
            ("Contratto delle priorità", "Workload contract", tree + "docs/contracts/workload-policy.md"),
            ("Manutenzione sul NAS", "On-device maintenance", tree + "wiki/docs/domains/preventive-storage.md"),
        ],
    ),
]


def render(english):
    global pdf, suffix
    suffix = "-en" if english else ""

    def tr(it, en):
        return en if english else it

    lang = tr("IT", "EN")
    guide = tr("Guida pratica", "User guide")
    pdf = Canvas(
        f"docs/Revival-OS-Manager-{lang}.pdf",
        pagesize=A4,
        lang=tr("it-IT", "en-GB"),
        invariant=1,
    )
    pdf.setTitle("Revival OS Manager " + version + " | " + guide + " · TS-419P+")
    pdf.setAuthor("Revival OS")
    pdf.setCreator("Revival OS Manager")
    mark(1, guide)
    box(0, 0, W, H, dark)
    box(43, 38, 33, 5, mint)
    txt(
        43,
        74,
        "REVIVAL OS    /    DESKTOP                                               TS-419P+     •     "
        + lang,
        10,
        "b",
        mint,
    )
    txt(41, 134, "Revival OS Manager", 44, "b", white)
    txt(
        43,
        166,
        guide
        + "   /   "
        + tr("Anteprima ", "Preview ")
        + version
        + "   /   "
        + tr("Dicembre", "December")
        + " 2026",
        14,
        "r",
        mint,
    )
    snap("hardware", (0, 0, 1280, 828), 196)
    txt(
        43,
        565,
        tr("Da dove vuoi iniziare?", "Where would you like to start?"),
        18,
        "b",
        white,
    )
    for i, (_, _, it, en, _) in enumerate(pages):
        link(
            43 + i // 6 * 263,
            601 + i % 6 * 23,
            f"{i + 2:02}     " + tr(it, en),
            "#" + str(i + 2),
            mint,
        )
    box(43, 738, 509, 1, "#42636B")
    para(
        43,
        764,
        tr(
            "Le schermate Linux usano un inventario di esempio. La spunta in Panoramica indica il collaudo del progetto sul TS-419P+. Per conoscere lo stato del tuo NAS, consulta la dashboard.",
            "These Linux screenshots use a sample inventory. The check mark in Overview records the project’s TS-419P+ hardware trial. Check the dashboard for the current state of your NAS.",
        ),
        505,
        11,
        17,
        white,
    )
    pdf.showPage()
    for n, (shot, rect, it, en, links) in enumerate(pages, 2):
        title = tr(it, en)
        sub, *content, warning, detail = tr(IT, EN)[shot]
        assert len(content) % 2 == 0
        mark(n, title)
        txt(43, 40, "REVIVAL OS    /    MANAGER     " + version, 9, "b", green)
        link(467, 40, tr("Indice", "Contents") + "   /   01", "#1")
        box(43, 56, 509, 1, "#C8DBDE")
        txt(43, 97, f"{n:02}", 25, "b", green)
        txt(96, 97, title, min(25, 451 / fm.stringWidth(title, "b", 1)), "b")
        txt(43, 126, sub, 10.6, "r", grey)
        snap(shot, rect, 148)
        y = 177 + rect[3] * 509 / rect[2]
        count = len(content) // 2
        for j in range(count):
            box(43, y - 13, 22, 22, "#DEF3ED", 6)
            txt(51, y + 2, str(j + 1), 10, "b", green)
            txt(77, y + 1, content[2 * j], 11.6, "b")
            y = para(77, y + 18, content[2 * j + 1], 473, 10.2, 14.4) + (
                12 if count == 4 else 20
            )
        print(lang, n, round(y))
        assert y < 715
        box(43, 699, 509, 68, "#FFF2D8", 7)
        txt(57, 719, warning, 10, "b", "#884004")
        end = para(57, 736, detail, 478, 9.6, 13, "#6F420E")
        assert end < 775.1
        for x, (a, b, url) in zip([43, 307], links):
            link(x, 796, tr(a, b), url)
        txt(
            43,
            824,
            "QNAP TS-419P+     /     "
            + tr("Inventario dimostrativo", "Sample inventory")
            + "     /     "
            + lang,
            8,
            "r",
            grey,
        )
        txt(513, 824, f"{n:02} / {len(pages) + 1:02}", 8, "b", green)
        pdf.showPage()
    pdf.save()


if __name__ == "__main__":
    render(False)
    render(True)
