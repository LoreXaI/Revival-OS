import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs

ApplicationWindow {
    id: win
    visible: true
    width: 1200
    height: 790
    minimumWidth: 1024
    minimumHeight: 700
    title: "Revival OS Manager"
    color: "#f2f5f7"
    font.pixelSize: 15
    readonly property color ink: "#192838"
    readonly property color muted: "#516378"
    readonly property color teal: "#00695d"
    readonly property color tealHover: "#005146"
    readonly property color tealTint: "#ddf2eb"
    readonly property color line: "#d3dee5"
    readonly property color focusRing: "#a45100"
    readonly property color bar: "#122435"
    readonly property color barInk: "#f1f7fa"
    readonly property color barMuted: "#d1e2eb"
    property bool en: api?.read("en", false) || false
    function t(it, eng) {
        return en ? eng : it;
    }
    property int page: 0
    property var device: api?.read("device", {}) || {}
    property var events: api?.history() || []
    property var host: ({})
    property var catalog: ({})
    property var files: ({})
    property bool busy: false
    property string status: ""
    property bool failed: false
    property string detail: ""
    property string topic: ""
    property string bodyText: ""
    property string action: ""
    property bool preview: api?.read("preview", false) || false
    property bool offline: api?.read("offline", false) || false
    property bool demo: false
    property var names: [t("Panoramica", "Overview"), t("Prima installazione", "First installation"), t("Aggiornamenti", "Updates"), t("Pacchetti", "Packages"), t("Ripristino", "Recovery"), t("Build e firma", "Build and signing"), t("Registro attività", "Activity log"), t("Impostazioni", "Settings")]
    property var help: [t("L’inventario manuale salva il modello e l’indirizzo solo su questo PC. Non apre una sessione e non conferma lo stato dei dischi.", "Manual inventory stores the model and address on this computer. It does not open a session or verify disks."), t("Il supporto USB contiene la root p1 e lo stato p2. Conserva una copia separata dei dati SATA. L’installazione persistente richiede una coppia kernel e RootFS1 verificata.", "USB holds root p1 and state p2. Back up SATA data separately. Persistent installation requires a verified kernel and RootFS1 pair."), t("La firma del progetto autentica la distribuzione. Una preview richiede adesione esplicita. Il bundle root non aggiorna kernel e soccorso. Il NAS verifica la firma del proprietario.", "Project signatures authenticate distribution. Previews require opt-in. A root bundle leaves kernel and rescue untouched. The NAS checks the owner signature."), t("Il gestore residente verifica firma, ABI e dipendenze del pacchetto. Dopo il cambio versione controlla servizio, dati e sessioni.", "The resident manager checks signature, ABI and dependencies. Check service, data and sessions after switching versions."), t("Il rollback della root riguarda p1. Il soccorso richiede kernel e RootFS1 funzionanti. Il recupero QTS dipende dal loader e non garantisce il recupero dei dati.", "Root rollback affects p1. Rescue requires a working kernel and RootFS1. QTS recovery depends on the loader and cannot guarantee data recovery."), t("Standard usa il template. Sviluppatore ricompila dai sorgenti esatti. Il vault protegge le chiavi del NAS. Conserva password e backup separati. Esegui solo kit che hai controllato.", "Standard uses a template. Developer rebuilds exact sources. The vault protects NAS keys. Store passwords and backups separately. Run only reviewed kits."), t("Completato riguarda la singola attività locale. Dopo un’interruzione controlla i file prima di riprovare. L’esportazione esclude percorsi, IP e chiavi.", "Completed refers to the local task only. Check files after interruption before retrying. Export omits paths, IPs and keys."), t("Offline usa la cache locale e continua a verificare firme e scadenze. Le prove usano una radice separata e dati sintetici.", "Offline mode uses cached files and still checks signatures and expiry. Tests use synthetic data and a separate root.")]
    function show(title, text) {
        topic = title;
        bodyText = text;
        overlayHelp.open();
    }
    function go(i) {
        if (!busy) {
            page = i;
            win.status = "";
            detail = "";
            scroll.contentItem.contentY = 0;
        }
    }
    function run(op, args) {
        if (!busy) {
            busy = true;
            failed = false;
            win.status = "";
            detail = "";
            scroll.contentItem.contentY = 0;
            action = op;
            api.run(op, args);
        }
    }
    function inspectPlan(name) {
        run("plan", {
            operation: name
        });
    }
    function syncCatalog(download) {
        catalog = {};
        run("catalog", {
            demo: demo,
            offline: offline,
            preview: preview,
            download: download
        });
    }
    Connections {
        target: api
        function onStep(step) {
            action = step;
        }
        function onFinished(op, result, error) {
            busy = false;
            events = api?.history() || [];
            failed = error !== "";
            if (op === "resident") {
                if (!error && result.activity) {
                    win.status = Qt.binding(() => t("Attività NAS · lettura completata", "NAS activity · snapshot received"));
                    return;
                }
                if (!error && result.app) {
                    const title = result.app.name + " · " + result.app.version + " · ";
                    const installed = !!result.installed;
                    win.status = Qt.binding(() => title + (installed
                        ? t("Installato. Controlla il servizio.", "Installed. Check service.")
                        : t("Verificato. Controlla i dati prima di installare.", "Verified. Review before installing.")));
                    return;
                }
                const hints = {
                    NAS_CERTIFICATE: t("Controlla il certificato PEM e la data del PC.", "Check the PEM certificate and PC clock."),
                    NAS_DENIED: t("Verifica account e ruolo amministratore.", "Check credentials and administrator role."),
                    NAS_SPACE: t("Spazio insufficiente sul NAS.", "Not enough free space on the NAS."),
                    NAS_CHANGED: t("Dati cambiati. Ripeti la verifica.", "Inputs changed. Verify again.")
                };
                win.status = error ? error + " · " + (hints[error] || t("Controlla lo stato nella dashboard prima di riprovare.", "Check dashboard status before retrying.")) : t("Stato aggiornamento sul NAS · ", "NAS update status · ") + result.phase;
                return;
            }
            if (op === "quick")
                outputPath = api.read("lastFolder", "");
            if (failed) {
                detail = error;
                if (op === "releases") {
                    remote = {};
                    win.status = offline ? t("Cache assente o incompleta. Disattiva Offline e risincronizza.", "Cache missing or incomplete. Turn off Offline and refresh.") : t("Impossibile verificare il download. Controlla rete e cartella, poi riprova.", "Could not verify the download. Check the network and folder, then retry.");
                    return;
                }
                if (error === "KIT_MODEL_MISMATCH") {
                    win.status = t("Il NAS selezionato non è supportato. Controlla il modello in Panoramica.", "The selected NAS is unsupported. Check its model in Overview.");
                    return;
                }
                if (error.startsWith("KIT_HOST")) {
                    win.status = t("Mancano strumenti sul PC. Apri i dettagli per vedere quali.", "Required tools are missing. See details.");
                    return;
                }
                const reasons = {
                    KIT_FOLDER_REQUIRED: t("Scegli la cartella della release che contiene kit.json.", "Select the release folder containing kit.json."),
                    KIT_MAC_INVALID: t("Inserisci due MAC diversi, nel formato 00:11:22:33:44:55.", "Enter two different MAC addresses such as 00:11:22:33:44:55."),
                    KIT_DIGEST_MISMATCH: t("Gli archivi non corrispondono alla release. Recupera una copia integra.", "The archives do not match the release. Obtain an intact copy."),
                    VAULT_UNLOCK_FAILED: t("Verifica nome del NAS, passphrase e vault.", "Check NAS name, passphrase and vault."),
                    KIT_IDENTITY_MISMATCH: t("Le chiavi non corrispondono alla copia USB. Usa il vault originale.", "Keys differ from the USB copy. Use the original vault."),
                    KIT_SIZE_INVALID: t("Controlla la capacità esatta in byte.", "Check the exact capacity in bytes.")
                };
                if (reasons[error]) {
                    win.status = reasons[error];
                    return;
                }
                if (op === "quick" && outputPath) {
                    win.status = t("Preparazione interrotta. Apri l’ultima cartella e controlla se contiene le nuove chiavi prima di riprovare.", "Preparation stopped. Check the last folder for new keys before retrying.");
                    return;
                }
                win.status = error + " · " + (error === "no-project-root" ? t("Radice ufficiale assente. Usa il catalogo di prova o il kit locale.", "Official root missing. Use the test catalog or a local kit.") : op === "inventory" ? t("Controlla modello, versione e indirizzo IPv4 privato.", "Check model, version and private IPv4 address.") : t("Controlla gli input e riprova. Consulta il registro.", "Check inputs and retry. See activity log."));
                return;
            }
            win.status = t("Controllo locale completato", "Local check complete");
            if (op === "releases") {
                remote = result;
                if (result.download) {
                    chosen = result.items.findIndex(r => r.tag === result.download.tag);
                    win.status = t("File scaricati e verificati. Nessuna installazione eseguita.", "Files downloaded and verified. Nothing installed.");
                    detail = JSON.stringify(result.download, null, 2);
                } else
                    win.status = result.items.length ? (offline ? t("Cache locale", "Local cache") : t("Catalogo aggiornato", "Catalog refreshed")) + "   ·   " + (result.last_sync || "").slice(0, 19).replace("T", " ") : t("Nessuna versione in questo canale. Prova Archivio.", "No release in this channel. Try Archive.");
                return;
            }
            if (op === "wsl") {
                host = result;
                failed = !result.ready;
                win.status = result.ready ? t("Ambiente Linux pronto", "Linux environment ready") : result.state === "restart-required" ? t("Riavvia Windows e torna in Impostazioni.", "Restart Windows and return to Settings.") : result.blockers.join(" · ");
                detail = JSON.stringify(result, null, 2);
                return;
            }
            if (op === "discover") {
                found = result;
                win.status = result.length ? t("Seleziona un annuncio e controlla il modello.", "Choose an announcement and check the model.") : t("Nessun annuncio compatibile. Puoi inserire l’indirizzo IP.", "No matching announcements. Enter an IP address.");
            }
            if (op === "folder") {
                releaseData = result;
                win.status = t("Kit e sorgenti verificati con il descrittore locale.", "Kit and sources checked against the local descriptor.");
            }
            if (op === "quick") {
                outputPath = result.folder;
                win.status = t("File pronti. Apri la cartella e conserva una copia delle chiavi.", "Files ready. Open the folder and back up your keys.");
                detail = JSON.stringify(result.report, null, 2);
            }
            if (op === "disks") {
                usb = result.filter(function (d) {
                    return d.bus === "USB" && d.size > 0 && d.serial && d.model && !d.blockers.includes("SYSTEM_DISK");
                });
                win.status = usb.length ? usb.map(diskText).join("\n") : t("Nessuna unità USB rilevata. Collegala e riprova.", "No USB drive detected. Connect one and retry.");
                detail = JSON.stringify(usb, null, 2);
            }
            if (op === "configure") {
                files = result;
                win.status = t("Configurazione creata. Verifica gli input prima di preparare.", "Configuration created. Review inputs before preparing.");
                detail = JSON.stringify(result, null, 2);
            }
            if (op === "inventory") {
                device = result;
                win.status = t("Inventario salvato sul PC", "Inventory saved locally");
            }
            if (op === "host") {
                host = result;
                win.status = result.ready ? t("Strumenti rilevati", "Tools found") : result.blockers.join(" · ");
                failed = !result.ready;
            }
            if (op === "catalog") {
                catalog = result;
                win.status = (demo ? t("Prova · ", "Test · ") : "") + (result.selected ? t("Manifest verificato", "Manifest verified") : t("Nessuna versione compatibile nel canale scelto", "No compatible release in this channel")) + " · " + result.files.length + t(" file scaricati", " files downloaded");
            }
            if (op === "plan") {
                failed = true;
                win.status = result.blockers.includes("MODEL") ? t("Identifica prima il NAS e verifica il modello.", "Identify the NAS and check its model first.") : t("La procedura richiede verifiche sul NAS. Consulta i passaggi prima di continuare.", "This procedure requires checks on the NAS. Review the steps before continuing.");
                detail = result.blockers.join(" · ") + "\n\n" + result.steps.join(" → ");
            }
            if (op === "capture" || op === "verify" || op === "assembly" || op === "vault") {
                detail = JSON.stringify(result, null, 2);
                win.status = t("Operazione locale completata", "Local operation completed");
            }
        }
    }
    onClosing: function (event) {
        if (busy)
            event.accepted = false;
    }
    component Txt: Label {
        color: ink
        font.pixelSize: 15
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        Layout.fillWidth: true
    }
    component H: Txt {
        font.pixelSize: 19
        font.weight: Font.DemiBold
    }
    component Sub: Txt {
        color: muted
        font.pixelSize: 14
        lineHeight: 1.18
    }
    component Act: Button {
        id: a
        property bool primary: false
        property bool selected: false
        property bool plain: false
        property bool onBar: false
        property int symbol: -1
        enabled: !busy
        implicitHeight: 42
        leftPadding: 15
        rightPadding: 15
        hoverEnabled: true
        background: Rectangle {
            radius: 9
            color: a.onBar ? (a.hovered ? "#254357" : "transparent")
                           : a.primary ? (a.hovered ? tealHover : teal)
                           : a.selected ? tealTint : a.hovered ? "#eaf0f3" : a.plain ? "transparent" : "white"
            border.width: a.visualFocus ? 2 : a.onBar ? 1 : a.plain || a.primary ? 0 : 1
            border.color: a.onBar ? (a.visualFocus ? "#87e4d1" : "#4a6374") : (a.visualFocus ? focusRing : line)
        }
        contentItem: RowLayout {
            spacing: 11
            Image {
                visible: a.symbol >= 0
                source: visible ? "i" + a.symbol + ".svg" : ""
                sourceSize.width: 20
                sourceSize.height: 20
            }
            Label {
                text: a.text
                font.weight: a.selected || a.primary ? Font.DemiBold : Font.Medium
                color: a.onBar ? barInk : a.primary ? "white" : a.selected ? teal : ink
                Layout.fillWidth: true
                horizontalAlignment: a.symbol >= 0 ? Text.AlignLeft : Text.AlignHCenter
            }
        }
    }
    component Help: Act {
        text: "?"
        implicitWidth: 30
        implicitHeight: 30
        leftPadding: 0
        rightPadding: 0
        Accessible.name: t("Aiuto per ", "Help for ") + names[page]
        background: Rectangle {
            radius: 15
            color: "white"
            border.color: parent.visualFocus ? "#1166ba" : teal
            border.width: parent.visualFocus ? 3 : 1
        }
        onClicked: show(names[page], help[page])
    }
    component Panel: Pane {
        Layout.fillWidth: true
        padding: 22
        background: Rectangle {
            radius: 12
            color: "white"
            border.color: line
        }
    }
    component Field: TextField {
        Layout.fillWidth: true
        implicitHeight: 42
        selectByMouse: true
        Accessible.name: placeholderText
        color: ink
        placeholderTextColor: muted
        background: Rectangle {
            radius: 7
            color: "white"
            border.color: parent.activeFocus ? teal : line
            border.width: parent.activeFocus ? 2 : 1
        }
    }
    component Tip: Txt {
        padding: 14
        color: "#75460b"
        background: Rectangle {
            color: "#fff2d9"
            radius: 8
        }
    }
    component MenuItemButton: Act {
        Layout.fillWidth: true
        plain: true
        selected: page === symbol
        text: names[symbol]
        onClicked: go(symbol)
    }
    header: Rectangle {
        height: 64
        color: bar
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 24
            anchors.rightMargin: 28
            spacing: 12
            Image {
                source: "logo.svg"
                sourceSize.width: 38
                sourceSize.height: 38
            }
            H {
                text: win.title
                color: barInk
            }
            Sub {
                Layout.fillWidth: false
                color: barMuted
                text: hostOS + "   /   " + t("Ambiente locale", "Local workspace")
            }
            Act {
                plain: true
                onBar: true
                text: en ? "IT" : "EN"
                Accessible.name: en ? "Italiano" : "English"
                onClicked: {
                    en = !en;
                    api.save("en", en);
                }
            }
        }
        Rectangle {
            height: 1
            width: parent.width
            color: "#4a6374"
            anchors.bottom: parent.bottom
        }
    }
    footer: Rectangle {
        height: 38
        color: "white"
        Rectangle {
            height: 1
            width: parent.width
            color: line
        }
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 24
            anchors.rightMargin: 24
            Sub {
                text: busy ? t("In corso · ", "Running · ") + action : t("Nessuna operazione in corso", "Idle")
            }
            Sub {
                Layout.fillWidth: false
                text: (offline ? "Offline   ·   " : "") + (demo ? t("Catalogo di prova", "Test catalog") : (en ? ["Stable", "Latest published", "Experimental", "Archive"] : ["Stabili", "Ultima pubblicata", "Sperimentali", "Archivio"])[distribution]) + "   /   Manager " + managerVersion
            }
        }
    }
    RowLayout {
        anchors.fill: parent
        spacing: 0
        Rectangle {
            Layout.preferredWidth: 244
            Layout.fillHeight: true
            color: "white"
            Rectangle {
                width: 1
                height: parent.height
                anchors.right: parent.right
                color: line
            }
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 16
                spacing: 5
                Sub {
                    text: t("DISPOSITIVO", "DEVICE")
                    font.pixelSize: 12
                    font.bold: true
                    font.letterSpacing: 1.2
                    Layout.leftMargin: 10
                    Layout.topMargin: 10
                    Layout.bottomMargin: 6
                }
                Act {
                    symbol: 8
                    Layout.fillWidth: true
                    text: device.model || t("Aggiungi NAS", "Add NAS")
                    onClicked: editor.open()
                }
                Sub {
                    text: device.model ? t("Inventario locale", "Local inventory") : t("Modalità locale", "Local mode")
                    Layout.leftMargin: 12
                    Layout.bottomMargin: 22
                    Layout.topMargin: 3
                }
                Repeater {
                    model: 7
                    MenuItemButton {
                        required property int index
                        symbol: index
                    }
                }
                Item {
                    Layout.fillHeight: true
                }
                MenuItemButton {
                    symbol: 7
                }
            }
        }
        ScrollView {
            id: scroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            contentWidth: availableWidth
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
            ColumnLayout {
                width: scroll.availableWidth - 72
                x: 36
                spacing: 16
                RowLayout {
                    Layout.topMargin: 30
                    Layout.bottomMargin: 4
                    spacing: 12
                    H {
                        text: page === 0 ? (device.model ? t("Il tuo NAS", "Your NAS") : t("Profilo hardware", "Hardware profile")) : names[page]
                        font.pixelSize: 26
                        Layout.fillWidth: false
                    }
                    Help {
                        objectName: "help"
                    }
                    Item {
                        Layout.fillWidth: true
                    }
                    Act {
                        objectName: "overviewNasActivity"
                        visible: page === 0 && device.matched === true && device.system === "Revival" && !offline && !demo
                        enabled: !busy
                        text: t("Attività NAS", "NAS activity")
                        onClicked: win.go(3)
                    }
                    Act {
                        visible: page === 0
                        text: device.model ? t("Modifica inventario", "Edit inventory") : t("Aggiungi NAS", "Add NAS")
                        primary: true
                        onClicked: editor.open()
                    }
                }
                ProgressBar {
                    visible: busy
                    indeterminate: busy
                    Layout.fillWidth: true
                }
                Txt {
                    visible: status !== ""
                    text: status
                    padding: 13
                    color: failed ? "#75460b" : teal
                    background: Rectangle {
                        color: failed ? "#fff2d9" : "#dcefeb"
                        radius: 8
                    }
                }
                Act {
                    visible: detail !== ""
                    text: t("Apri risultato", "View result")
                    onClicked: show(names[page], detail)
                }
                Loader {
                    Layout.fillWidth: true
                    sourceComponent: [overview, install, updates, packages, recovery, build, history, settings][page]
                }
                Item {
                    height: 24
                }
            }
        }
    }
    component Line: Rectangle {
        Layout.fillWidth: true
        height: 1
        color: line
    }
    Component {
        id: overview
        ColumnLayout {
            spacing: 18
            Panel {
                contentItem: ColumnLayout {
                    spacing: 18
                    RowLayout {
                        spacing: 18
                        Image {
                            source: "nas.svg"
                            sourceSize.width: 100
                            sourceSize.height: 88
                        }
                        ColumnLayout {
                            spacing: 6
                            H {
                                text: device.model ? (device.matched ? profile.vendor + " " : "") + device.model : profile.vendor + " " + profile.model
                                font.pixelSize: 22
                            }
                            Sub {
                                text: device.model ? device.system + " " + device.version + "   ·   " + device.address : profile.architecture + "   ·   " + profile.variant
                            }
                            Sub {
                                text: device.model ? t("Inserimento manuale · ", "Manual entry · ") + device.recorded : t("Preparazione offline disponibile", "Offline preparation available")
                            }
                        }
                    }
                    Line {
                        visible: record.visible
                    }
                    ColumnLayout {
                        id: record
                        objectName: "hardwareEvidence"
                        property var audit: profile.hardware_update
                        visible: !!audit && (!device.model || device.model === profile.model)
                        spacing: 12
                        RowLayout {
                            Txt {
                                font.weight: Font.DemiBold
                                font.pixelSize: 17
                                text: t("Aggiornamento ", "Update ") + record.audit.from + " → " + record.audit.to
                            }
                            Txt {
                                Layout.fillWidth: false
                                padding: 7
                                leftPadding: 12
                                rightPadding: 12
                                font.pixelSize: 14
                                font.weight: Font.DemiBold
                                color: "#146448"
                                text: t("✓  Qualificato su hardware", "✓  Hardware qualified")
                                background: Rectangle {
                                    color: "#e0f3ea"
                                    radius: 6
                                }
                            }
                            Help {
                                Accessible.name: t("Risultati del collaudo", "Qualification results")
                                onClicked: show(profile.model + "   ·   " + record.audit.date, t("Sul NAS di laboratorio l’aggiornamento firmato ha usato il soccorso USB esistente. L’impronta della root avviata coincide con quella candidata. I servizi sono tornati operativi. Il collaudo riguarda questo aggiornamento. Prima installazione da QTS e nuovo writer RootFS1 hanno prove separate.", "The lab NAS applied the signed update through existing USB rescue. The booted root matched the candidate digest and services resumed. First installation from QTS and the new RootFS1 writer have separate evidence.") + "\n\n" + record.audit.evidence)
                            }
                        }
                        Sub {
                            text: t("Risultati del banco di prova", "Lab results") + "   ·   " + record.audit.date + "   ·   " + profile.model
                        }
                        RowLayout {
                            spacing: 18
                            Repeater {
                                model: record.audit.checks
                                ColumnLayout {
                                    required property string modelData
                                    Layout.fillWidth: true
                                    Sub {
                                        text: ({
                                                "root-sha256": "Root · SHA-256",
                                                "gpt-both": t("Layout GPT", "GPT layout"),
                                                "raid1": "RAID 1",
                                                "ext4": "ext4"
                                            })[modelData]
                                    }
                                    Txt {
                                        font.weight: Font.Medium
                                        text: ({
                                                "root-sha256": t("Corrispondente", "Matched"),
                                                "gpt-both": t("Invariato", "Unchanged"),
                                                "raid1": t("Integro", "Healthy"),
                                                "ext4": t("Nessun errore", "No errors")
                                            })[modelData]
                                    }
                                }
                            }
                        }
                    }
                }
            }
            Tip {
                visible: !!device.model && !device.matched
                text: t("Modello non supportato. Controlla l’etichetta sul NAS.", "Unsupported model. Check the NAS label.")
            }
            H {
                text: t("Operazioni", "Actions")
                Layout.topMargin: 6
            }
            GridLayout {
                columns: 2
                rowSpacing: 12
                columnSpacing: 12
                Layout.fillWidth: true
                Repeater {
                    model: 4
                    Act {
                        id: tile
                        required property int index
                        symbol: index + 1
                        text: names[symbol]
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        implicitHeight: 82
                        onClicked: go(symbol)
                        contentItem: RowLayout {
                            spacing: 16
                            Image {
                                source: "i" + tile.symbol + ".svg"
                                sourceSize.width: 26
                                sourceSize.height: 26
                            }
                            ColumnLayout {
                                spacing: 4
                                Txt {
                                    text: tile.text
                                    font.weight: Font.DemiBold
                                    font.pixelSize: 16
                                }
                                Sub {
                                    text: [t("Prepara un NAS da QTS", "Prepare a NAS from QTS"), t("Controlla le release", "Check releases"), t("Applicazioni e attività NAS", "Apps and NAS activity"), t("Scegli come recuperare il NAS", "Choose a recovery path")][tile.index]
                                }
                            }
                            Label {
                                text: "›"
                                font.pixelSize: 25
                                color: muted
                            }
                        }
                    }
                }
            }
            RowLayout {
                Sub {
                    text: t("Prima di assemblare un’immagine, controlla gli strumenti del PC.", "Check the tools on this computer before assembling an image.")
                }
                Act {
                    text: t("Controlla ambiente", "Check environment")
                    onClicked: run("host", {})
                }
            }
        }
    }
    Component {
        id: install
        ColumnLayout {
            id: wizard
            spacing: 16
            property int step: 0
            property var steps: [t("Dispositivo", "Device"), t("Prerequisiti", "Prerequisites"), t("Preparazione", "Preparation"), t("Avvio e verifica", "Boot and verification")]
            RowLayout {
                Repeater {
                    model: wizard.steps
                    Act {
                        required property int index
                        required property string modelData
                        text: modelData
                        selected: index === wizard.step
                        Layout.fillWidth: true
                        onClicked: wizard.step = index
                    }
                }
            }
            Panel {
                contentItem: ColumnLayout {
                    spacing: 16
                    H {
                        text: wizard.steps[wizard.step]
                    }
                    Txt {
                        text: [t("Controlla l’etichetta del NAS, la versione QTS e il pannello. Banco di riferimento", "Check the NAS label, QTS version and panel. Reference hardware") + " · " + profile.model + " / " + profile.variant + " / QTS " + profile.qts_lab, t("Conserva dati, configurazione e due copie indipendenti della NOR. Verifica tabella MTD e disponibilità del recupero QNAP con un secondo PC.", "Save data, configuration and two independent NOR copies. Check the MTD table and QNAP recovery availability on a second PC."), t("Sul PC prepara chiavi, coppia di avvio e USB coerenti. Confronta preflight NOR, digest e rilettura prima di intervenire sul NAS.", "Prepare keys, a matched boot pair and USB on the PC. Compare NOR preflight, digests and readback before touching the NAS."), t("Sul banco si verifica prima il soccorso in RAM senza USB e dischi dati, poi la root USB in sola lettura e l’accesso amministrativo. Valuta il volume dati separatamente.", "Lab checks start with RAM rescue without USB or data drives, then read-only USB root and admin access. Review the data volume separately.")][wizard.step]
                    }
                    Sub {
                        text: (device.model || t("NAS da identificare", "NAS unidentified")) + "   " + (device.system || "") + " " + (device.version || "")
                    }
                    RowLayout {
                        Act {
                            text: t("Inventario", "Inventory")
                            onClicked: editor.open()
                        }
                        Act {
                            text: t("Analizza requisiti", "Review requirements")
                            onClicked: inspectPlan("install")
                        }
                        Item {
                            Layout.fillWidth: true
                        }
                        Act {
                            primary: true
                            text: wizard.step < 3 ? t("Continua la guida", "Continue guide") : names[5]
                            onClicked: {
                                if (wizard.step < 3)
                                    wizard.step++;
                                else
                                    openBuild(false);
                            }
                        }
                    }
                }
            }
            Tip {
                text: t("Guida senza scritture sul NAS. Avvio, soccorso e ritorno QTS verificati sul banco. La migrazione completa con gli artefatti della preview resta da documentare. Non caricare un bundle Revival in QTS.", "Read-only guide. Boot, rescue and QTS return verified on lab hardware. Full migration with the preview artifacts remains undocumented. Never upload a Revival bundle to QTS.")
            }
        }
    }
    component Channel: RowLayout {
        CheckBox {
            visible: demo
            text: t("Preview di prova", "Test preview")
            checked: preview
            enabled: !busy
            onClicked: {
                preview = checked;
                api.save("preview", checked);
                catalog = {};
                win.status = "";
            }
        }
        CheckBox {
            text: "Offline"
            checked: offline
            enabled: !busy
            onClicked: {
                offline = checked;
                remote = {};
                api.save("offline", checked);
                catalog = {};
                win.status = "";
            }
        }
        CheckBox {
            text: t("Catalogo di prova", "Test catalog")
            checked: demo
            enabled: !busy
            onClicked: {
                demo = checked;
                catalog = {};
                win.status = "";
            }
        }
    }
    property var remote: ({})
    property int distribution: 0
    property int category: 0
    property int chosen: 0
    property bool devSelection: false
    readonly property var release: remote.items?.[chosen] || ({})
    function refreshReleases(destination) {
        const tag = release.tag || "";
        if (!destination) {
            remote = {};
            chosen = 0;
        }
        run("releases", {
            channel: ["stable", "latest", "experimental", "archive"][distribution],
            kind: category === 0 ? "firmware" : "manager",
            tag: tag,
            destination: destination || "",
            offline: offline
        });
    }
    FolderDialog {
        id: downloadTarget
        title: t("Dove salvo i file verificati?", "Where should I save verified files?")
        onAccepted: refreshReleases(api.local(selectedFolder))
    }
    component DownloadPanel: Panel {
        contentItem: ColumnLayout {
            spacing: 13
            RowLayout {
                H {
                    text: t("Download da GitHub", "GitHub downloads")
                }
                Sub {
                    Layout.fillWidth: false
                    text: "LoreXaI / Revival-OS"
                }
                Help {
                    onClicked: show(t("Canali di rilascio", "Release channels"), t("Stabili mostra le release definitive. Ultima pubblicata include le anteprime. Sperimentali raccoglie le prerelease. Archivio mostra tutto. Il catalogo TUF autorizza i download. Per la 1.90 il Manager controlla le impronte già incluse. Le altre versioni possono essere solo consultabili. Per installare sul NAS occorre comunque la firma del proprietario.", "Stable shows final releases. Latest published includes previews. Experimental lists prereleases. Archive shows all. The TUF catalog authorizes downloads. For 1.90 Manager checks embedded digests. Other releases may be view-only. The NAS still requires the owner signature."))
                }
            }
            RowLayout {
                ComboBox {
                    id: product
                    objectName: "product"
                    enabled: !busy
                    Layout.fillWidth: true
                    model: ["Revival OS", "Revival OS Manager"]
                    currentIndex: category
                    Accessible.name: t("Prodotto", "Product")
                    onActivated: {
                        category = currentIndex;
                        refreshReleases("");
                    }
                }
                ComboBox {
                    objectName: "channel"
                    enabled: !busy
                    Layout.fillWidth: true
                    model: [t("Stabili", "Stable"), t("Ultima pubblicata", "Latest published"), t("Sperimentali", "Experimental"), t("Archivio", "Archive")]
                    currentIndex: distribution
                    Accessible.name: t("Canale", "Channel")
                    onActivated: {
                        distribution = currentIndex;
                        refreshReleases("");
                    }
                }
                Act {
                    text: offline ? t("Leggi cache", "Read cache") : t("Cerca versioni", "Check releases")
                    primary: !remote.items
                    onClicked: refreshReleases("")
                }
            }
            Sub {
                visible: !remote.items
                text: t("Scegli un canale e cerca le versioni. Il download richiede una scelta separata.", "Choose a channel and check releases. Download is a separate action.")
            }
            ComboBox {
                visible: (remote.items?.length || 0) > 1
                enabled: !busy
                Layout.fillWidth: true
                model: (remote.items || []).map(function (r) {
                    return r.tag + "   ·   " + r.name;
                })
                currentIndex: chosen
                Accessible.name: t("Versione", "Release")
                onActivated: {
                    chosen = currentIndex;
                    win.status = "";
                    win.detail = "";
                    win.remote = ({
                            items: remote.items,
                            last_sync: remote.last_sync
                        });
                }
            }
            ColumnLayout {
                visible: !!release.tag
                spacing: 9
                Line {}
                RowLayout {
                    H {
                        text: release.name || release.tag || ""
                    }
                    Txt {
                        Layout.fillWidth: false
                        font.weight: Font.DemiBold
                        color: release.prerelease ? "#875114" : teal
                        text: release.prerelease ? t("Anteprima", "Preview") : t("Stabile", "Stable")
                    }
                }
                Sub {
                    text: (release.published_at || "").slice(0, 10) + "    ·    " + (release.tag || "") + "    ·    " + (release.commit || "").slice(0, 12)
                }
                Txt {
                    text: (release.assets || []).map(function (a) {
                        return a.name;
                    }).join("    ·    ")
                }
                Tip {
                    visible: !release.pinned
                    text: t("Versione consultabile. Nessun elenco verificato dei file per questa versione. Controlla la pagina ufficiale prima di procedere.", "View only. No verified list of files for this version. Review the official release page before proceeding.")
                }
                Sub {
                    visible: !!release.pinned
                    text: release.trust === "tuf" ? t("Metadati TUF verificati. Il download controlla i file prima di salvarli.", "TUF metadata verified. Files are checked before saving.") : t("Versione storica autorizzata da TUF. Il Manager verifica le impronte incluse prima di salvare.", "TUF allows this historical version. Manager checks the embedded digests before saving.")
                }
                RowLayout {
                    Act {
                        visible: !!release.pinned
                        primary: true
                        text: t("Scarica e verifica…", "Download and verify…")
                        onClicked: downloadTarget.open()
                    }
                    Act {
                        text: t("Note di rilascio", "Release notes")
                        onClicked: show(release.name, release.notes || release.tag)
                    }
                    Act {
                        visible: !offline
                        text: t("Apri GitHub ↗", "Open GitHub ↗")
                        onClicked: Qt.openUrlExternally("https://github.com/LoreXaI/Revival-OS/releases/tag/" + encodeURIComponent(release.tag))
                    }
                }
                RowLayout {
                    visible: !!remote.download
                    Act {
                        text: t("Apri download", "Open download")
                        onClicked: api.openDownload()
                    }
                    Act {
                        visible: !!remote.kit || !!remote.developer
                        primary: true
                        text: remote.kit ? t("Usa questo kit", "Use this kit") : t("Build da sorgenti", "Build from source")
                        onClicked: {
                            devSelection = !!remote.developer;
                            if (devSelection)
                                files = {
                                    config: remote.developer
                                };
                            else
                                releaseData = remote.kit;
                            openBuild(false, devSelection);
                        }
                    }
                }
            }
        }
    }
    component ResidentPanel: Panel {
        id: endpoint
        objectName: "residentPanel"
        property bool apps: false
        property var reviewed: ({})
        property var activity: null
        property string readAt: ""
        property bool available: device.system === "Revival" && !!device.matched && !offline && !demo
        function workLabel(value) {
            return value === "background" ? t("in background", "background") : t("ordinario", "ordinary");
        }
        function declarationText(work) {
            if (!work)
                return t("Priorità non dichiarata o non riportata dal NAS. Con lo schema 1 il servizio eredita la priorità di avvio.", "No priority declaration reported. Schema 1 services inherit their launch priority.");
            const labels = [t("Richiesta di priorità firmata e ammessa dal NAS · servizio ", "Signed priority request accepted by the NAS · service ") + workLabel(work.default)];
            for (const name of Object.keys(work.workloads).sort())
                labels.push(name + " " + workLabel(work.workloads[name]));
            return labels.join(" · ") + "\n" + t("Effetto sui processi non verificato.", "Process priority has not been verified.");
        }
        function activityText(snapshot) {
            const states = {
                idle: t("Inattivo", "Idle"), disabled: t("Disabilitato", "Disabled"),
                scheduled: t("Pianificato", "Scheduled"), pending: t("In attesa", "Pending"),
                running: t("In corso", "Running"), observing: t("In verifica", "Observing"),
                retry_wait: t("Riprova in attesa", "Waiting to retry"), attention: t("Da verificare", "Needs attention"),
                deferred: t("Rinviato", "Deferred"), error: t("Errore", "Error"),
                missed: t("Finestra saltata", "Missed window")
            };
            const signals = {
                quiet: t("Carico contenuto", "Low load"), cpu: t("Carico CPU elevato", "High CPU load"),
                memory: t("Memoria ridotta o sotto pressione", "Low memory or memory pressure"), io: t("Attività disco elevata", "High disk activity"),
                mixed: t("Carico su più risorse", "Multiple resources busy"), maintenance: t("Attività RAID", "RAID activity")
            };
            const jobs = {"smart-short": t("SMART breve", "Short SMART"), "smart-long": t("SMART esteso", "Extended SMART"), "raid-check": t("Verifica RAID", "RAID check")};
            const actions = {
                check: t("Verifica", "Check"), repair: t("Riparazione", "Repair"),
                recover: t("Ricostruzione", "Recovery"), resync: t("Risincronizzazione", "Resync"),
                frozen: t("Sincronizzazione sospesa", "Sync suspended"),
                reshape: t("Riconfigurazione", "Reshape")
            };
            const results = {passed: t("riuscito", "passed"), failed: t("fallito", "failed"), mismatch: t("discrepanze", "mismatch")};
            const reasons = {
                standby: t("dischi in standby", "drives in standby"),
                busy: t("storage occupato", "storage busy"),
                network: t("traffico elevato o contatori in aggiornamento", "high network load or counters updating"),
                load: t("carico di sistema elevato", "high system load"),
                storage_lock: t("accesso allo storage in attesa", "awaiting storage access"),
                storage_protection: t("protezione storage attiva", "storage protection active"),
                protection_pending: t("attesa verifica protezioni", "awaiting protection check"),
                storage_layout: t("preparazione del volume", "volume preparation"),
                disk_stalled: t("I/O senza avanzamento", "I/O not progressing"),
                settling: t("attesa di un secondo campione", "awaiting a second sample"),
                retry_daily: t("riprova giornaliera", "daily retry"),
                retry_cooldown: t("riprova differita", "retry delayed"),
                retry_exhausted: t("tentativi esauriti", "no retries left"),
                identity: t("identità dei dischi da verificare", "drive identity needs verification"),
                clock: t("orario da verificare", "clock needs verification"),
                policy: t("pianificazione non valida", "invalid schedule"),
                policy_changed: t("pianificazione aggiornata", "schedule updated"),
                activation: t("pianificazione attivata", "schedule activated"),
                migration: t("storico da riconfermare", "history needs confirmation"),
                rescheduled: t("pianificazione aggiornata", "schedule updated"),
                scheduled: t("turno di calendario", "calendar slot"),
                recovered: t("turno recuperato", "missed slot carried forward"),
                state: t("stato storage non disponibile", "storage status unavailable"),
                unsupported: t("test non supportato", "unsupported test"),
                readonly: t("scrittura non verificata", "write access unverified"),
                raid_checkpoint: t("punto di ripresa RAID attivo", "RAID checkpoint active"),
                raid_unconfirmed: t("verifica Linux MD da confermare", "Linux MD check unconfirmed"),
                sysfs_access: t("comando RAID non disponibile", "RAID command unavailable"),
                sysfs_restore: t("ripristino protezioni da verificare", "verify protection restoration"),
                stopping: t("spegnimento in corso", "shutting down"),
                slow_smart: t("test SMART oltre la durata prevista", "SMART test taking longer than expected"),
                disk_stats: t("contatori I/O non verificabili", "I/O counters unverified"),
                mismatch: t("discrepanze rilevate", "mismatch detected"),
                failed: t("controllo fallito", "check failed")
            };
            const active = snapshot.status === "running" ? jobs[snapshot.job] : "";
            const listed = snapshot.jobs.some(row => row.job === snapshot.job);
            const lines = [(!listed && jobs[snapshot.job] || t("Manutenzione", "Maintenance")) + " · "
                + (states[snapshot.status] || t("Dati assenti", "Unavailable"))
                + (reasons[snapshot.reason] ? " · " + reasons[snapshot.reason] : "")
                + (active && snapshot.job === "raid-check" ? t(" · Gestione automatica Linux", " · Managed by Linux") : "")];
            for (const row of snapshot.jobs) {
                lines.push(jobs[row.job] + " · " + states[row.state]
                    + (Number.isInteger(row.percent) ? " " + row.percent + "%" : "")
                    + (Number.isInteger(row.smart_passed) ? t(" · test superati nel turno ", " · tests passed this cycle ") + row.smart_passed + "/2" : "")
                    + (row.state === "pending" && active && row.job !== snapshot.job ? " · " + active + t(" in corso", " running") : "")
                    + (row.overdue ? t(" · in ritardo", " · overdue") : "")
                    + (reasons[row.reason] ? " · " + reasons[row.reason] : "")
                    + (Number.isInteger(row.next_event) && row.next_event > 0
                        ? (row.state === "scheduled" ? t(" · appuntamento ", " · scheduled for ") : t(" · rivalutazione da ", " · reconsider from "))
                            + new Date(row.next_event * 1000).toISOString().slice(0, 16).replace("T", " ") + " UTC" : "")
                    + (row.last_verified ? t(" · ultimo esito verificato ", " · last verified result ") + results[row.last_verified] : ""));
            }
            lines.push((snapshot.sample_expired ? t("Campione scaduto", "Expired sample")
                : signals[snapshot.signal] || t("Carico non disponibile", "Load unavailable"))
                + (actions[snapshot.md_action] ? " · " + actions[snapshot.md_action] : "")
                + (Number.isInteger(snapshot.check_kib_s) ? " · " + snapshot.check_kib_s + " KiB/s" : "")
                + (Number.isInteger(snapshot.sample_age) ? t(" · età alla lettura ", " · age at retrieval ") + snapshot.sample_age + " s" : ""));
            return lines.join("\n");
        }
        function clearReview() {
            reviewed = {};
            activity = null;
            confirm.checked = false;
        }
        function send(verb) {
            const args = {
                action: verb,
                address: device.address,
                user: account.text,
                password: credential.text,
                certificate: pem.text,
                file: bundle.text,
                offline: offline,
                demo: demo,
                consent: confirm.checked,
                review: reviewed
            };
            credential.clear();
            clearReview();
            run("resident", args);
        }
        Connections {
            target: win
            function onDeviceChanged() {
                credential.clear();
                endpoint.clearReview();
                pem.clear();
            }
            function onOfflineChanged() {
                credential.clear();
                endpoint.clearReview();
            }
            function onDemoChanged() {
                credential.clear();
                endpoint.clearReview();
            }
        }
        Connections {
            target: api
            function onFinished(op, result, error) {
                if (op === "resident" && !error && result.app && !result.installed && endpoint.apps)
                    endpoint.reviewed = result;
                if (op === "resident" && !error && result.activity && endpoint.apps && endpoint.available) {
                    endpoint.activity = result.activity;
                    endpoint.readAt = Qt.formatDateTime(new Date(), "yyyy-MM-dd hh:mm:ss");
                }
            }
        }
        contentItem: ColumnLayout {
            spacing: 10
            H {
                text: endpoint.activity ? t("Attività NAS", "NAS activity") : endpoint.apps ? t("Pacchetto sul NAS", "Package on NAS") : t("Verifica sul NAS", "Verify on NAS")
            }
            Txt {
                objectName: "nasActivity"
                visible: !!endpoint.activity
                text: endpoint.activity ? endpoint.activityText(endpoint.activity) : ""
            }
            Sub {
                visible: !!endpoint.activity
                text: t("Lettura del ", "Retrieved ") + endpoint.readAt + " · "
                    + t("Per i dettagli e la pianificazione apri Manutenzione storage nella dashboard.", "For details and scheduling, open Storage maintenance on the dashboard.")
            }
            Sub {
                visible: !endpoint.activity
                text: endpoint.available ? t("Confronta l’indirizzo e usa il certificato pubblico PEM della dashboard già verificato. Le credenziali servono per una sola operazione.", "Check the address and use the previously verified public dashboard PEM certificate. Credentials apply to one operation.") : t("Per connetterti registra un TS-419P+ con sistema Revival. Disattiva Offline e Catalogo di prova.", "Register a TS-419P+ running Revival and disable Offline and Test catalog to connect.")
            }
            ColumnLayout {
                visible: endpoint.available
                enabled: !busy
                Layout.fillWidth: true
                RowLayout {
                    Field {
                        id: pem
                        readOnly: true
                        placeholderText: t("Certificato HTTPS del NAS (.pem)", "NAS HTTPS certificate (.pem)")
                        onTextChanged: endpoint.clearReview()
                    }
                    Act {
                        text: t("Certificato…", "Certificate…")
                        onClicked: picker.pick(pem)
                    }
                }
                RowLayout {
                    Field {
                        id: bundle
                        readOnly: true
                        placeholderText: endpoint.apps ? t("Pacchetto applicativo .swu", "Application package .swu") : t("Aggiornamento di sistema .swu", "System update .swu")
                        onTextChanged: endpoint.clearReview()
                    }
                    Act {
                        text: t("File…", "File…")
                        onClicked: picker.pick(bundle)
                    }
                }
                RowLayout {
                    Field {
                        id: account
                        placeholderText: t("Amministratore NAS", "NAS administrator")
                        onTextChanged: endpoint.clearReview()
                    }
                    Field {
                        id: credential
                        echoMode: TextInput.Password
                        placeholderText: t("Password della dashboard", "Dashboard password")
                    }
                }
                Tip {
                    text: endpoint.reviewed.app ? endpoint.reviewed.app.name + " · " + endpoint.reviewed.app.version + " · " + endpoint.reviewed.app.abi + "\nSHA-256 " + endpoint.reviewed.sha256 + "\n" + t("Ferma il servizio e salva i dati prima di installare.", "Stop the service and back up data before installation.") : endpoint.apps ? t("La verifica invia il pacchetto. Per installarlo devi confermare di nuovo.", "Verification uploads the package. Installation requires another confirmation.") : t("L’invio occupa spazio sul NAS. Per riavviare in manutenzione usa la dashboard dopo la verifica.", "Upload uses NAS storage. Use the dashboard for the maintenance reboot after verification.")
                }
                Txt {
                    objectName: "declaredWork"
                    visible: !!endpoint.reviewed.app
                    text: visible ? endpoint.declarationText(endpoint.reviewed.app.declared_work) : ""
                }
                CheckBox {
                    id: confirm
                    text: (endpoint.reviewed.app ? t("Autorizzo l’installazione su ", "I authorize installation on ") : t("Confermo il NAS e l’operazione su ", "I confirm this operation on ")) + (device.address || "") + ":8443"
                }
                RowLayout {
                    property bool ready: confirm.checked && pem.text.length > 0 && credential.text.length > 0 && account.text.length > 0 && endpoint.available
                    Act {
                        objectName: "readNasActivity"
                        visible: endpoint.apps && !endpoint.reviewed.app
                        enabled: parent.ready
                        text: t("Leggi attività NAS", "Read NAS activity")
                        onClicked: endpoint.send("activity")
                    }
                    Act {
                        visible: !endpoint.apps
                        enabled: parent.ready
                        text: t("Leggi stato", "Check status")
                        onClicked: endpoint.send("status")
                    }
                    Act {
                        primary: true
                        enabled: parent.ready && bundle.text.length > 0
                        text: endpoint.reviewed.app ? t("Installa pacchetto", "Install package") : t("Invia per verifica", "Send for verification")
                        onClicked: endpoint.send(endpoint.apps ? (endpoint.reviewed.app ? "install" : "inspect") : "stage")
                    }
                }
            }
        }
    }
    Component {
        id: updates
        ColumnLayout {
            spacing: 16
            DownloadPanel {}
            ResidentPanel {}
            Panel {
                visible: demo
                contentItem: ColumnLayout {
                    spacing: 12
                    H {
                        text: t("Catalogo di prova · dati sintetici", "Test catalog · synthetic data")
                    }
                    Channel {}
                    H {
                        visible: !!catalog.selected
                        text: catalog.selected?.release_id || ""
                    }
                    Sub {
                        visible: !!catalog.selected
                        text: (catalog.selected?.notes || "") + "\n" + (catalog.selected?.source_commit || "")
                    }
                    Sub {
                        visible: !!catalog.last_sync
                        text: t("Sincronizzato", "Synced") + " · " + catalog.last_sync
                    }
                    RowLayout {
                        Act {
                            text: t("Verifica catalogo", "Check catalog")
                            primary: true
                            onClicked: syncCatalog(false)
                        }
                        Act {
                            visible: !!catalog.selected
                            text: t("Scarica e verifica", "Download and verify")
                            onClicked: syncCatalog(true)
                        }
                        Act {
                            visible: !!catalog.selected
                            text: t("Dettagli", "Details")
                            onClicked: show(names[2], JSON.stringify(catalog, null, 2))
                        }
                    }
                }
            }
            Panel {
                contentItem: ColumnLayout {
                    spacing: 12
                    H {
                        text: t("Aggiornamento della root", "Root update")
                    }
                    Txt {
                        text: t("Solo per Revival già avviabile. Prepara il bundle con USB offline, root di rollback e chiavi in servizio. Nella dashboard apri Sistema → Aggiornamenti e pacchetti. Verifica la root prima del riavvio in manutenzione.", "Requires bootable Revival. Prepare the bundle with offline USB, rollback root and current keys. In the dashboard open System → Updates and packages. Verify root before maintenance reboot.")
                    }
                    Sub {
                        text: t("Dopo il riavvio controlla identità, versione, prova di avvio, p2, servizi e volumi.", "After reboot check identity, version, trial boot, p2, services and volumes.")
                    }
                    RowLayout {
                        Act {
                            text: t("Analizza requisiti", "Review requirements")
                            onClicked: inspectPlan("update")
                        }
                        Act {
                            text: t("Prepara aggiornamento", "Prepare update")
                            onClicked: openBuild(true)
                        }
                    }
                }
            }
        }
    }
    Component {
        id: packages
        ColumnLayout {
            ResidentPanel {
                apps: true
            }
            spacing: 16
            Sub {
                text: t("Profili del gestore residente documentati sul banco. Versioni installate e disponibilità da verificare sul NAS.", "Resident profiles documented on lab hardware. Check installed versions and availability on the NAS.")
            }
            Repeater {
                model: Object.keys(profile.packages)
                Panel {
                    id: pkg
                    required property string modelData
                    contentItem: RowLayout {
                        H {
                            text: profile.packages[pkg.modelData]
                        }
                        Sub {
                            text: t("Versione ignota", "Unknown version")
                        }
                        Act {
                            text: t("Procedura", "Procedure")
                            onClicked: show(profile.packages[pkg.modelData], help[3] + "\n\n" + t("Nella dashboard apri Sistema → Aggiornamenti e pacchetti. Arresta il servizio, seleziona il file .swu dell’app e scegli Verifica il pacchetto. Controlla ID e versione prima di installare. Per tornare indietro scegli Ripristina a servizio fermo.", "Open System → Updates and packages in the dashboard. Stop the service, choose the app .swu and verify the package. Check ID and version before installing. To roll back, restore while stopped."))
                        }
                    }
                }
            }
            Tip {
                text: t("Usa solo pacchetti compatibili. Il gestore residente decide se accettare la firma e le dipendenze.", "Use compatible packages only. The resident manager decides whether to accept signatures and dependencies.")
            }
            Act {
                primary: true
                text: t("Analizza requisiti", "Review requirements")
                onClicked: inspectPlan("package")
            }
        }
    }
    Component {
        id: recovery
        ColumnLayout {
            spacing: 16
            Panel {
                contentItem: ColumnLayout {
                    spacing: 14
                    H {
                        text: t("Che cosa osservi sul NAS?", "What do you see on the NAS?")
                    }
                    ComboBox {
                        id: condition
                        Layout.fillWidth: true
                        Accessible.name: names[4]
                        model: [t("Stato sconosciuto o nessun soccorso", "Unknown state or no rescue"), t("Revival attivo, torno alla root precedente", "Revival running, restore previous root"), t("Prova di avvio in sospeso", "Pending trial boot"), t("Root USB assente, soccorso disponibile", "Missing USB root, rescue available"), t("Problema con un’applicazione", "Application issue"), t("Voglio tornare a QTS", "Return to QTS")]
                        onActivated: {
                            win.status = "";
                            detail = "";
                        }
                    }
                    Txt {
                        text: [t("Fermati e verifica alimentazione, collegamenti e disponibilità del soccorso. Un timeout da solo non identifica il guasto.", "Stop and check power, connections and rescue availability. A timeout alone cannot identify the fault."), t("Serve un bundle di recupero firmato per la root attuale. Usa la procedura di aggiornamento e verifica p1 dopo il riavvio. p2 e SATA restano separati.", "Use a recovery bundle signed for the current root. Follow the update procedure and check p1 after reboot. p2 and SATA are separate."), t("Da RootFS1 usa il rollback associato al bundle in prova. Verifica l’identità della root al riavvio.", "Use the trial bundle’s rollback from RootFS1. Verify root identity after reboot."), t("A NAS spento scollega la USB. Con la coppia di avvio funzionante, avvia normalmente senza Reset. Verifica il soccorso in RAM e l’immagine prima di ripristinare p1.", "Power down before removing USB. With a working boot pair, boot normally without Reset. Check RAM rescue and image before restoring p1."), t("Ferma il servizio e usa il ripristino del singolo pacchetto nella dashboard. Controlla dati e configurazione.", "Stop the service and roll back the individual package in the dashboard. Check data and configuration."), t("Verifica modello, backup e risposta del loader. Segui la guida QNAP con un secondo PC. Rimuovi i vassoi solo a NAS spento e verifica QTS prima di reinserirli. Il recupero non garantisce i dati.", "Check model, backups and loader response. Follow QNAP’s guide with a second PC. Remove trays only with power off and check QTS before reinserting. Data recovery is not guaranteed.")][condition.currentIndex]
                    }
                    RowLayout {
                        Act {
                            primary: true
                            text: t("Verifica percorso", "Check path")
                            onClicked: inspectPlan(["diagnose", "rollback", "trial", "rescue", "package", "vendor"][condition.currentIndex])
                        }
                        Act {
                            visible: condition.currentIndex === 5 && !offline
                            text: t("Guida QNAP ↗", "QNAP guide ↗")
                            onClicked: Qt.openUrlExternally(profile.vendor_guide)
                        }
                    }
                }
            }
            Panel {
                contentItem: ColumnLayout {
                    spacing: 12
                    H {
                        text: t("Immagine di sistema sul PC", "System image on this PC")
                    }
                    Sub {
                        text: t("Lavora su file offline. Il backup della USB non include i dati SATA.", "Use offline files. A USB backup excludes SATA data.")
                    }
                    RowLayout {
                        Field {
                            id: src
                            placeholderText: t("File immagine", "Image file")
                        }
                        Act {
                            text: t("Sfoglia", "Browse")
                            onClicked: picker.pick(src)
                        }
                    }
                    Field {
                        id: sha
                        placeholderText: t("SHA-256 atteso per la verifica", "Expected SHA-256 for verification")
                    }
                    RowLayout {
                        Act {
                            text: t("Verifica immagine", "Verify image")
                            onClicked: run("verify", {
                                source: src.text,
                                sha256: sha.text.trim()
                            })
                        }
                        Act {
                            text: t("Crea copia verificata…", "Create verified copy…")
                            onClicked: {
                                copyFile.input = src.text;
                                copyFile.open();
                            }
                        }
                        Act {
                            text: t("Elenca unità", "List drives")
                            onClicked: run("disks", {})
                        }
                    }
                }
            }
        }
    }
    property var usb: []
    property var found: []
    property var releaseData: ({})
    property bool updateMode: false
    property string outputPath: api?.read("lastFolder", "") || ""
    function openBuild(update, developer = false) {
        devSelection = developer;
        updateMode = update;
        go(5);
    }
    function diskText(d) {
        return d.model + "   ·   " + (d.size / 1e9).toFixed(2) + " GB   ·   " + d.serial.slice(-8);
    }
    Component {
        id: build
        ColumnLayout {
            id: easy
            objectName: "quickWizard"
            property int step: 0
            property bool advanced: devSelection
            spacing: 14
            FolderDialog {
                id: outputFolder
                onAccepted: workspace.text = api.local(selectedFolder)
            }
            RowLayout {
                H {
                    text: advancedButton.checked ? t("Configurazione avanzata", "Advanced configuration") : t("Cosa vuoi preparare?", "What would you like to prepare?")
                }
                CheckBox {
                    id: advancedButton
                    checked: easy.advanced
                    objectName: "advanced"
                    text: t("Avanzate", "Advanced")
                    enabled: !busy
                    onClicked: easy.advanced = checked
                }
            }
            Loader {
                visible: easy.advanced
                active: visible
                sourceComponent: advancedBuild
                Layout.fillWidth: true
            }
            Panel {
                visible: !easy.advanced
                contentItem: ColumnLayout {
                    spacing: 14
                    enabled: !busy
                    RowLayout {
                        Act {
                            symbol: 1
                            text: t("Prima installazione", "First installation")
                            selected: !updateMode
                            Layout.fillWidth: true
                            onClicked: {
                                updateMode = false;
                                easy.step = 0;
                            }
                        }
                        Act {
                            symbol: 2
                            text: t("Aggiornamento", "Update")
                            selected: updateMode
                            Layout.fillWidth: true
                            onClicked: {
                                updateMode = true;
                                easy.step = 0;
                            }
                        }
                    }
                    Line {}
                    ColumnLayout {
                        visible: easy.step === 0
                        spacing: 14
                        H {
                            text: t("Scegli la cartella della release", "Choose the release folder")
                        }
                        Sub {
                            text: t("Seleziona la cartella che contiene il kit locale e i sorgenti. Il Manager confronta entrambi con le impronte del descrittore incluso.", "Select the folder with the local kit and source archive. Manager checks both against the enclosed descriptor.")
                        }
                        RowLayout {
                            Act {
                                text: t("Scegli cartella…", "Choose folder…")
                                primary: !releaseData.folder
                                onClicked: releaseFolder.open()
                            }
                            Act {
                                visible: localFolders.length === 1
                                text: t("Usa copia locale", "Use local copy")
                                onClicked: {
                                    releaseData = {};
                                    run("folder", {
                                        folder: localFolders[0]
                                    });
                                }
                            }
                            Sub {
                                text: releaseData.folder ? releaseData.folder.split(/[\\\/]/).pop() : t("Serve la cartella con kit.json", "Select the folder containing kit.json")
                            }
                        }
                        Sub {
                            visible: !!releaseData.folder
                            text: t("Archivi coerenti · ", "Matching archives · ") + (releaseData.kernel || "")
                        }
                        Tip {
                            text: t("Usa solo una copia di provenienza nota. La verifica locale non autentica l’editore.", "Only use a copy from a known source. Local checks do not authenticate the publisher.")
                        }
                        Act {
                            visible: !!releaseData.folder
                            primary: true
                            text: t("Continua", "Continue")
                            onClicked: easy.step = 1
                        }
                    }
                    ColumnLayout {
                        visible: easy.step === 1
                        spacing: 12
                        H {
                            text: profile.vendor + " " + profile.model
                        }
                        Sub {
                            text: t("Assegna un nome a questo NAS. Se hai già un vault, inserisci il nome scelto alla creazione.", "Name this NAS. For an existing vault, enter the name used when it was created.")
                        }
                        RowLayout {
                            Field {
                                id: owner
                                placeholderText: t("Nome breve, es. casa", "Short name, e.g. home")
                            }
                            ComboBox {
                                id: panel
                                model: [t("Pannello del NAS…", "NAS panel…"), t("Senza opzione LCD", "No LCD option"), "QU43 v1.3 · A125"]
                                Accessible.name: t("Pannello", "Panel")
                            }
                            Help {
                                onClicked: show(t("Identifica il NAS", "Identify your NAS"), t("Controlla il modello completo sull’etichetta. Abilita A125 solo se scheda e pannello sono confermati. Leggi i MAC delle porte LAN 1 e 2 nella configurazione di rete e verifica l’ordine fisico PHY 0 e 1. Se hai dubbi fermati.", "Read the full model on the label. Enable A125 only on a confirmed board and panel. Find the LAN 1 and 2 MAC addresses in network settings and confirm physical order PHY 0 and 1. Stop if unsure."))
                            }
                        }
                        RowLayout {
                            visible: !updateMode
                            Field {
                                id: mac0
                                placeholderText: "MAC · LAN 1"
                            }
                            Field {
                                id: mac1
                                placeholderText: "MAC · LAN 2"
                            }
                        }
                        Sub {
                            visible: !updateMode
                            text: t("Collega la USB, premi Rileva USB e controlla modello, capacità e ultime cifre del seriale. Il Manager usa solo la capacità e salva il file sul PC.", "Connect USB, select Find USB and check model, size and serial suffix. Manager uses only the capacity and saves a file locally.")
                        }
                        RowLayout {
                            visible: !updateMode
                            ComboBox {
                                id: medium
                                Layout.fillWidth: true
                                Accessible.name: "USB"
                                model: [t("Scegli USB…", "Choose USB…")].concat(usb.map(diskText))
                                onActivated: capacity.text = currentIndex > 0 ? String(usb[currentIndex - 1].size) : ""
                            }
                            Act {
                                text: t("Rileva USB", "Find USB")
                                onClicked: {
                                    capacity.clear();
                                    medium.currentIndex = 0;
                                    run("disks", {});
                                }
                            }
                        }
                        Field {
                            id: capacity
                            visible: !updateMode && medium.currentIndex === 0
                            placeholderText: t("Oppure capacità esatta in byte", "Or enter exact capacity in bytes")
                        }
                        FileRow {
                            id: before
                            visible: updateMode
                            hint: t("Copia offline dell’intera USB attuale", "Offline copy of the entire current USB")
                        }
                        Sub {
                            visible: updateMode
                            text: t("Il Manager ricava la versione di ripristino dalla copia e verifica che le chiavi corrispondano.", "Manager extracts the rollback root from the copy and matches its keys.")
                        }
                    }
                    ColumnLayout {
                        visible: easy.step === 2
                        spacing: 12
                        H {
                            text: t("Firma per ", "Sign for ") + owner.text
                        }
                        CheckBox {
                            id: makeNew
                            visible: !updateMode
                            text: t("È la prima installazione, crea le mie chiavi", "First installation, create my keys")
                        }
                        FileRow {
                            id: existing
                            visible: updateMode || !makeNew.checked
                            hint: t("Seleziona il vault delle chiavi", "Select the key vault")
                        }
                        Field {
                            id: newSecret
                            placeholderText: t("Passphrase del vault · minimo 12 caratteri", "Vault passphrase · at least 12 characters")
                            echoMode: TextInput.Password
                        }
                        Field {
                            id: confirmSecret
                            visible: !updateMode && makeNew.checked
                            placeholderText: t("Ripeti passphrase", "Repeat passphrase")
                            echoMode: TextInput.Password
                        }
                        RowLayout {
                            Sub {
                                id: workspace
                                text: homeFolder
                            }
                            Act {
                                text: t("Cambia destinazione", "Change destination")
                                onClicked: outputFolder.open()
                            }
                        }
                        Tip {
                            text: t("Il kit locale viene eseguito sul PC con accesso alle chiavi. Salva il vault e l’eventuale chiave administrator separatamente dalla passphrase.", "The local kit runs on your PC with access to keys. Store the vault and any administrator key separately from the passphrase.")
                        }
                        CheckBox {
                            id: review
                            text: t("Autorizzo questo kit e confermo il modello e i dati inseriti", "I authorize this kit and confirm the model and inputs")
                        }
                    }
                    RowLayout {
                        visible: easy.step > 0
                        Act {
                            text: t("Indietro", "Back")
                            onClicked: {
                                easy.step--;
                                review.checked = false;
                                win.status = "";
                            }
                        }
                        Act {
                            primary: true
                            text: easy.step === 1 ? t("Continua", "Continue") : updateMode ? t("Firma aggiornamento", "Sign update") : t("Prepara immagine", "Prepare image")
                            onClicked: {
                                if (easy.step === 1) {
                                    if (!owner.text || panel.currentIndex === 0 || (updateMode ? !before.path : (!mac0.text || !mac1.text || !capacity.text))) {
                                        failed = true;
                                        win.status = t("Completa i dati del NAS e del supporto.", "Complete NAS and media details.");
                                        return;
                                    }
                                    easy.step = 2;
                                    win.status = "";
                                    return;
                                }
                                const create = !updateMode && makeNew.checked;
                                if (!review.checked || newSecret.text.length < 12 || (create ? newSecret.text !== confirmSecret.text : !existing.path)) {
                                    failed = true;
                                    win.status = t("Controlla vault, passphrase e autorizzazione.", "Check vault, passphrase and consent.");
                                    return;
                                }
                                run("quick", {
                                    folder: releaseData.folder,
                                    descriptor_hash: releaseData.descriptor_hash,
                                    device: owner.text,
                                    mode: updateMode ? "update" : "standard",
                                    panel: panel.currentIndex === 1 ? "none" : "a125",
                                    eth0: mac0.text,
                                    eth1: mac1.text,
                                    bytes: capacity.text,
                                    before: before.path,
                                    vault: existing.path,
                                    create: create,
                                    password: newSecret.text,
                                    parent: workspace.text,
                                    consent: review.checked
                                });
                                newSecret.clear();
                                confirmSecret.clear();
                                review.checked = false;
                            }
                        }
                    }
                }
            }
            RowLayout {
                Act {
                    text: t("Controlla ambiente", "Check environment")
                    onClicked: run("host", {
                        mode: updateMode ? "update" : "standard"
                    })
                }
                Act {
                    visible: !!outputPath
                    text: t("Apri ultima cartella", "Open last folder")
                    onClicked: api.openOutput()
                }
            }
        }
    }
    FolderDialog {
        id: releaseFolder
        onAccepted: {
            releaseData = {};
            run("folder", {
                folder: api.local(selectedFolder)
            });
        }
    }
    Component {
        id: advancedBuild
        ColumnLayout {
            spacing: 16
            Panel {
                contentItem: ColumnLayout {
                    spacing: 14
                    H {
                        text: t("Preparazione locale", "Local preparation")
                    }
                    ComboBox {
                        id: mode
                        currentIndex: devSelection ? 2 : 0
                        Layout.fillWidth: true
                        Accessible.name: names[5]
                        model: ["Standard · Template", t("Aggiornamento · Firma del bundle", "Update · Sign bundle"), t("Sviluppatore · Buildroot", "Developer · Buildroot")]
                        onActivated: consent.checked = false
                    }
                    Sub {
                        text: help[5]
                    }
                    RowLayout {
                        Field {
                            id: config
                            text: files.config || ""
                            Connections {
                                target: win
                                function onFilesChanged() {
                                    config.text = files.config || "";
                                }
                            }
                            placeholderText: t("Configurazione del kit (.json)", "Kit configuration (.json)")
                            onTextChanged: consent.checked = false
                        }
                        Act {
                            text: t("Sfoglia", "Browse")
                            onClicked: picker.pick(config)
                        }
                    }
                    Field {
                        id: pass
                        visible: mode.currentIndex !== 2
                        echoMode: TextInput.Password
                        placeholderText: t("Passphrase del vault", "Vault passphrase")
                    }
                    Tip {
                        text: mode.currentIndex === 2 ? t("Buildroot può scaricare sorgenti e occupare molto spazio. Richiede rete.", "Buildroot may download sources and use substantial space. Requires network.") : t("Il kit esegue codice sul PC e usa le chiavi del dispositivo indicato nel JSON. Controlla identità, percorsi e destinazione.", "The kit runs code locally and uses keys for the device in the JSON. Check identity, paths and destination.")
                    }
                    CheckBox {
                        id: consent
                        text: t("Ho verificato kit e configurazione e ne autorizzo l’esecuzione", "I reviewed the kit and configuration and authorize execution")
                    }
                    RowLayout {
                        Act {
                            primary: true
                            text: t("Prepara", "Prepare")
                            onClicked: {
                                if (!consent.checked || !config.text) {
                                    failed = true;
                                    win.status = t("Seleziona e verifica la configurazione.", "Select and review the configuration.");
                                    return;
                                }
                                run("assembly", {
                                    config: config.text,
                                    password: pass.text,
                                    mode: ["standard", "update", "developer"][mode.currentIndex],
                                    offline: offline,
                                    consent: consent.checked
                                });
                                pass.clear();
                                consent.checked = false;
                            }
                        }
                        Act {
                            text: t("Controlla ambiente", "Check environment")
                            onClicked: run("host", {
                                mode: ["standard", "update", "developer"][mode.currentIndex]
                            })
                        }
                        Act {
                            text: t("Importa chiavi", "Import keys")
                            onClicked: vault.open()
                        }
                    }
                    Sub {
                        visible: !!host.backend
                        text: (host.backend || "") + "   ·   " + (Number(host.free_bytes) / 1073741824).toFixed(1) + " GiB " + t("liberi", "free")
                    }
                }
            }
        }
    }
    Component {
        id: history
        ColumnLayout {
            spacing: 12
            RowLayout {
                Sub {
                    text: t("Eventi locali · UTC", "Local events · UTC") + "   /   " + events.length
                }
                Act {
                    primary: true
                    text: t("Anteprima diagnostica", "Preview diagnostics")
                    onClicked: show("JSON", api.diagnostics())
                }
            }
            Sub {
                visible: !events.length
                text: t("Nessuna attività registrata.", "No activity recorded.")
            }
            Repeater {
                model: events.slice(0, 60)
                Act {
                    required property var modelData
                    Layout.fillWidth: true
                    symbol: 6
                    text: modelData.at.slice(0, 19).replace("T", " ") + "     " + modelData.operation + "     " + modelData.state + "   " + modelData.code
                    onClicked: show(modelData.operation, JSON.stringify(modelData, null, 2))
                }
            }
        }
    }
    Component {
        id: settings
        ColumnLayout {
            spacing: 16
            Panel {
                contentItem: ColumnLayout {
                    spacing: 14
                    H {
                        text: t("Lingua e catalogo", "Language and catalog")
                    }
                    ComboBox {
                        model: ["Italiano", "English"]
                        currentIndex: en ? 1 : 0
                        Accessible.name: t("Lingua", "Language")
                        onActivated: {
                            en = currentIndex === 1;
                            api.save("en", en);
                        }
                    }
                    Channel {}
                    Sub {
                        text: help[7]
                    }
                    Line {}
                    H {
                        text: hostOS + "   /   " + t("Strumenti di preparazione", "Preparation tools")
                    }
                    Sub {
                        text: hostOS === "Windows" ? t("Verifica WSL 2 e la distribuzione Revival-Manager. Per assemblare usa il backend Linux.", "Check WSL 2 and the Revival-Manager distribution. Use Linux for assembly.") : t("Controlla dipendenze, architettura e spazio disponibile.", "Check dependencies, architecture and available space.")
                    }
                    RowLayout {
                        Act {
                            primary: true
                            text: t("Controlla ambiente", "Check environment")
                            onClicked: run("host", {})
                        }
                        Act {
                            visible: !!host.backend
                            text: t("Dettagli", "Details")
                            onClicked: show(hostOS, JSON.stringify(host, null, 2))
                        }
                    }
                    ColumnLayout {
                        visible: hostOS === "Windows"
                        spacing: 10
                        Tip {
                            text: t("Attiva WSL 2 con privilegi amministrativi. Dopo l’eventuale riavvio configura la distribuzione separata Revival-Manager. Servono Internet e spazio su disco.", "Enable WSL 2 as administrator. After any restart, set up the separate Revival-Manager distribution. Internet access and disk space are required.")
                        }
                        CheckBox {
                            id: wslConsent
                            text: t("Autorizzo la configurazione sul PC", "I authorize setup on this computer")
                        }
                        RowLayout {
                            Act {
                                text: t("Attiva WSL 2", "Enable WSL 2")
                                enabled: !busy && wslConsent.checked && !offline
                                onClicked: {
                                    run("wsl", {
                                        action: "enable",
                                        consent: true
                                    });
                                    wslConsent.checked = false;
                                }
                            }
                            Act {
                                text: t("Configura Linux", "Set up Linux")
                                enabled: !busy && wslConsent.checked && !offline
                                onClicked: {
                                    run("wsl", {
                                        action: "setup",
                                        consent: true
                                    });
                                    wslConsent.checked = false;
                                }
                            }
                        }
                    }
                    Act {
                        text: t("Rimuovi inventario manuale", "Remove manual inventory")
                        visible: !!device.model
                        onClicked: {
                            device = {};
                            api.save("device", {});
                            win.status = t("Inventario rimosso", "Inventory removed");
                        }
                    }
                }
            }
        }
    }
    component Sheet: Popup {
        anchors.centerIn: Overlay.overlay
        width: 560
        modal: true
        focus: true
        padding: 26
        background: Rectangle {
            color: "white"
            border.color: line
            radius: 14
        }
        Overlay.modal: Rectangle {
            color: "#6523343e"
        }
    }
    component FileRow: RowLayout {
        property alias path: fieldInput.text
        property alias hint: fieldInput.placeholderText
        Layout.fillWidth: true
        Field {
            id: fieldInput
        }
        Act {
            text: "…"
            Accessible.name: fieldInput.placeholderText
            onClicked: picker.pick(fieldInput)
        }
    }
    Sheet {
        id: editor
        objectName: "editor"
        onOpened: {
            modelInput.text = device.model || "";
            address.text = device.address || "";
            version.text = device.version || "";
            system.currentIndex = Math.max(0, system.find(device.system || "?"));
            found = [];
            win.status = "";
            modelInput.forceActiveFocus();
        }
        ColumnLayout {
            width: parent.width
            spacing: 14
            H {
                text: t("Identifica il NAS", "Identify your NAS")
            }
            Sub {
                text: t("Sul router apri Dispositivi connessi e confronta il MAC con l’etichetta del NAS. Copia l’IP e il modello completo, incluso il +. Leggi sistema e versione nella schermata Informazioni del NAS.", "Open Connected devices on the router and match the MAC to the NAS label. Copy the IP and full model, including the +. Check system and version in the NAS information panel.")
            }
            RowLayout {
                Act {
                    visible: !offline
                    text: busy ? t("Ricerca…", "Looking…") : t("Cerca in rete", "Find on network")
                    onClicked: {
                        found = [];
                        run("discover", {});
                    }
                }
                Sub {
                    text: offline ? t("Offline · inserisci i dati manualmente", "Offline · enter details manually") : t("Solo annunci Bonjour. Nessun accesso al NAS.", "Bonjour advertisements only. No NAS login.")
                }
            }
            Sub {
                visible: !!status
                text: status
            }
            ComboBox {
                visible: found.length > 0
                Layout.fillWidth: true
                Accessible.name: t("Dispositivi rilevati", "Discovered devices")
                model: [t("Scegli dispositivo…", "Choose a device…")].concat(found.map(function (d) {
                    return d.name + "   ·   " + d.address;
                }))
                onActivated: if (currentIndex > 0) {
                    address.text = found[currentIndex - 1].address;
                    modelInput.clear();
                    version.clear();
                    system.currentIndex = 0;
                }
            }
            Field {
                id: modelInput
                maximumLength: 48
                placeholderText: t("Modello esatto · ", "Exact model · ") + profile.model
            }
            Field {
                id: address
                maximumLength: 15
                placeholderText: t("Indirizzo IPv4 nella rete locale", "LAN IPv4 address")
            }
            RowLayout {
                ComboBox {
                    id: system
                    model: ["?", "QTS", "Revival", "RootFS1"]
                    Accessible.name: t("Sistema", "System")
                }
                Field {
                    id: version
                    placeholderText: t("Versione osservata", "Observed version")
                }
            }
            RowLayout {
                Item {
                    Layout.fillWidth: true
                }
                Act {
                    text: t("Annulla", "Cancel")
                    onClicked: editor.close()
                }
                Act {
                    primary: true
                    text: t("Salva sul PC", "Save locally")
                    onClicked: {
                        editor.close();
                        run("inventory", {
                            model: modelInput.text,
                            address: address.text,
                            system: system.currentText,
                            version: version.text
                        });
                    }
                }
            }
        }
    }
    Sheet {
        id: vault
        onClosed: {
            secret.clear();
            repeatSecret.clear();
        }
        ColumnLayout {
            width: parent.width
            spacing: 12
            H {
                text: t("Crea vault dalle chiavi del kit", "Create vault from kit keys")
            }
            Sub {
                text: "host-key, administrator.pub, release.key, release.pub, swupdate.key, swupdate.pub"
            }
            RowLayout {
                Field {
                    id: keys
                    placeholderText: t("Cartella delle chiavi", "Key folder")
                }
                Act {
                    text: "…"
                    Accessible.name: t("Cartella", "Folder")
                    onClicked: folder.open()
                }
            }
            Field {
                id: identity
                placeholderText: t("Identità del dispositivo nel JSON", "Device identity from JSON")
            }
            Field {
                id: out
                placeholderText: t("Percorso assoluto del nuovo vault", "Absolute path to new vault")
            }
            Field {
                id: secret
                echoMode: TextInput.Password
                placeholderText: t("Passphrase · minimo 12 caratteri", "Passphrase · minimum 12 characters")
            }
            Field {
                id: repeatSecret
                echoMode: TextInput.Password
                placeholderText: t("Ripeti passphrase", "Repeat passphrase")
            }
            Sub {
                visible: secret.text !== repeatSecret.text
                text: t("Le passphrase non coincidono", "Passphrases do not match")
            }
            RowLayout {
                Act {
                    text: t("Annulla", "Cancel")
                    onClicked: vault.close()
                }
                Act {
                    text: t("Crea vault", "Create vault")
                    primary: true
                    enabled: secret.text.length >= 12 && secret.text === repeatSecret.text
                    onClicked: {
                        run("vault", {
                            source: keys.text,
                            output: out.text,
                            device: identity.text,
                            password: secret.text
                        });
                        vault.close();
                    }
                }
            }
        }
    }
    Sheet {
        id: overlayHelp
        objectName: "overlayHelp"
        width: 640
        ColumnLayout {
            width: parent.width
            spacing: 18
            H {
                text: topic
            }
            ScrollView {
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(390, Math.max(100, body.implicitHeight + 12))
                clip: true
                TextArea {
                    id: body
                    text: bodyText
                    readOnly: true
                    selectByMouse: true
                    wrapMode: TextEdit.Wrap
                    textFormat: TextEdit.PlainText
                    color: ink
                    background: null
                }
            }
            RowLayout {
                Act {
                    visible: topic === "JSON"
                    text: t("Esporta JSON…", "Export JSON…")
                    onClicked: report.open()
                }
                Item {
                    Layout.fillWidth: true
                }
                Act {
                    primary: true
                    text: t("Chiudi", "Close")
                    onClicked: overlayHelp.close()
                }
            }
        }
    }
    FolderDialog {
        id: folder
        onAccepted: keys.text = api.local(selectedFolder)
    }
    FileDialog {
        id: picker
        property var field
        function pick(f) {
            field = f;
            open();
        }
        onAccepted: field.text = api.local(selectedFile)
    }
    FileDialog {
        id: copyFile
        property string input
        fileMode: FileDialog.SaveFile
        onAccepted: run("capture", {
            source: input,
            output: api.local(selectedFile)
        })
    }
    FileDialog {
        id: report
        fileMode: FileDialog.SaveFile
        defaultSuffix: "json"
        onAccepted: {
            failed = !api.exportReport(selectedFile, bodyText);
            overlayHelp.close();
            win.status = failed ? t("Scegli un nuovo file JSON.", "Choose a new JSON file.") : t("Diagnostica salvata", "Diagnostics saved");
        }
    }
}
