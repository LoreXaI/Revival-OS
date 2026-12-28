# SPDX-License-Identifier: GPL-3.0-or-later
"""Join the original PHY-01 register and the SIM-08 extensions without erasing any verdict."""
import json
from .resume import HISTORY, original
from .transfer import read

CHANGES = {
    "MD01":("smentita sul ferro in isolamento","96 senza client intenzionali. Progresso 35,976 MiB/s su 47,87 s dopo assestamento. Massimo sostenibile e costo netto restano aperti.", "solo"),
    "MD02":("parziale","Il massimo di sistema è 195,31 MiB/s e il massimo campionato riportato dal kernel è 38,03 MiB/s in isolamento. Nessuna osservazione interna delle singole decisioni.", "solo"),
    "MD03":("rinviata","Custodia e annullamento provati sul check isolato a limiti invariati. Nessun confronto con NFS o ritiro di un tetto temporaneo sulla 96.", "solo"),
    "MD10":("rinviata","La seconda serie include una pausa da 299 ms a 1 MiB anche senza check. Nessuna serie fisica durante il check per verificare la periodicità di B05.", "report"),
    "MD11":("parziale nel guest","Custodia del file anonimo provata in ARM926. Restano da verificare la lettura anticipata e il costo sui concorrenti con dischi reali.", "reader"),
    "MD04":("identità verificata","Impronte delle note md-mod e raid1 conformi ai due ELF della p1 corrente. Il percorso di contesa richiede S5.", "report"),
    "MD06":("parziale","Avvio isolato e annullamento confermati sul ferro dopo due veti prima del comando. Nove campioni, CPU globale 100%. Mancano i tempi dei singoli task.", "solo"),
    "NET11":("compatibile","155 e 260 repliche in GET distinti, deficit aggregati dello stesso numero di segmenti. Nessuna cronologia trasferibile al caso storico da 526.", "report"),
    "NET13":("parziale","Somma dei segmenti per trame esatta nei due GET senza repliche, sottostima di tre in entrambi i GET con recuperi. Manca il punto di taglio.", "score"),
    "NET20":("rinviata","PENDING distinto da DIAG_FUTURE. I quattro GET brevi non attraversano rinnovi SMART a dischi attivi.", "sd1"),
    "MEM02":("parziale","A 1 MiB la massima passa da 102 a 299 ms con la medesima dose e profondità. La geometria non basta a prevedere la durata.", "report"),
    "MEM09":("parziale","Buddyinfo della 96 ai due bordi di un avvio escluso, con 13 blocchi di ordine 10 in entrambi. Mancano contesa e pagine effettivamente assegnate.", "queues"),
    "MD09":("parziale","27,79 ms globali per MiB di check inclusi controlli e fondo. Non basta per verificare la banda SMB residua. Occorrono fasi simultanee a pari profilo.", "solo"),
    "MEM10":("funzionale nel guest","Inode anonimo e aperture separate, A/A e ABBA, controlli caldo e freddo. Il recupero di blocchi e inode non dimostra un beneficio fisico.", "reader"),
    "APP01":("parziale","BAAB 4/4. Continuità confermata su RAM QD1 in entrambi i confronti. Soglia banda 95% raggiunta una volta su due. Ordine precedente preservato.", "score")
}

ADDED = [
    ("08-1","MD01","SIM-08 v1","Le attese seguono il tetto o il checkpoint?", "S5.6 e coppie S5.7/8 per causa, almeno quattro cicli quando disponibili."),
    ("08-2","MD10","SIM-08 v1","La ripresa interferisce con i GET da RAM?", "Stessi estremi, OFF/ON/OFF, variare prima fase e poi taglia, conservare le pause senza motivo 1."),
    ("08-3","MD06","SIM-08 v2","Il secondo task pronto è il worker RAID1?", "S7 su intervalli osservabili, PID e inizio. Presenza esatta a ogni decisione e soglia tre non osservabili in v1."),
    ("08-4","MD05","SIM-08 v2","Le barriere distinguono il traffico di manutenzione?", "Per lavoro misto mancano R1BIO_IsSync con ACTION_CHECK e cronologia delle barriere nella build v1."),
    ("08-5","MD09","SIM-08 v2","È motivata una campagna patch?", "Associazione fisica ripetibile, pari progresso, costo dei risvegli totali, integrità e candidato reversibile."),
    ("08-6","MD06","SCHED-R3","Quali priorità sono osservabili e quali sono trasmesse ai BIO?", "Separare task, classe I/O richiesta, fusione e coda effettiva. Nessuna variazione di produzione.")
]


DECISIONS = {
    "08-1": ("compatibile ma non discriminata", "Il profilo nativo resta lontano dal tetto sui campioni lenti. Per distinguere causa 1 e 3 serve S5, a parità di cap effettivo e geometria.", "resume-v1/solo"),
    "08-2": ("rinviata", "Manutenzione e GET acquisiti separatamente. Prima del confronto servono guardie comuni e collaudo dei tempi di rilascio.", "resume-v1/mixed"),
    "08-3": ("parziale nel guest", "S7 ricostruisce attese da transizioni complete. Non si può censire ogni task eseguibile nell’istante del controllo.", "phy01-sonde"),
    "08-4": ("non osservabile in v1", "Il tempo della singola richiesta include altre fasi. Nessuna attribuzione alle barriere da soli intervalli.", "phy01-sonde"),
    "08-5": ("differita", "Nessuna correlazione fisica verificata fra attese per il limite e pause a pari servizio. Misurare anche il costo di tutti i risvegli.", "resume-v1/freeze"),
    "08-6": ("parziale", "ARM conferma il percorso di inizializzazione dell’IRQ CESA e i BIO del check senza ereditarietà automatica. Effetto sulle fusioni ignoto.", "resume-v1/priorities-r3"),
}


def register():
    pins = original()
    def get(name):
        return read(HISTORY/name, pins["phy01/"+name])
    inventory = {x["id"]:x for x in get("v1/inventory.json")}
    rows = get("v3/register.json")
    if len(rows)!=60 or set(inventory)!={x["id"] for x in rows} or CHANGES.keys()-inventory.keys():
        raise ValueError("coverage")
    if {a[0] for a in ADDED} != DECISIONS.keys() or any(a[1] not in inventory for a in ADDED):
        raise ValueError("extensions")
    for x in rows:
        key=x["id"]
        x.update({f:inventory[key][f] for f in ("source","question","priority")})
        if key in CHANGES:
            state,reason,record=CHANGES[key]
            x["previous"]=dict(outcome=x["outcome"],reason=x["reason"],record=x["record"])
            x.update(outcome=state, reason=reason, record="resume-v1/"+record)
    return dict(schema="phy01-resume-register-1", base=pins["phy01/v3/register.json"],
                inventory=pins["phy01/v1/inventory.json"], original_questions=rows,
                extensions=[dict(id=k,parent=p,source=s,question=q,discriminant=d,
                                 outcome=DECISIONS[k][0], reason=DECISIONS[k][1], record=DECISIONS[k][2])
                            for k,p,s,q,d in ADDED])


if __name__=="__main__":
    print(json.dumps(register(),indent=2,ensure_ascii=False))
