# GROW-FINAL-02 · Il client più lento recupera senza penalizzare quello più veloce?

**Nel calendario E256 rispetta questo obiettivo su tutte le geometrie considerate. E384 riduce maggiormente la dispersione, con 59 piccole perdite puntuali e più anticipo inutilizzato.** Le verifiche di concorrenza, attivazione e persistenza restano distinte. La dispersione qui riguarda client alternativi, ciascuno da solo.

Da `tools/kirkwood-sim` eseguire `python3 -B -m growfinal.goals` e `python3 -B -m unittest growfinal.test_goals`. Il replay riprende [ALIGN-01](../../../wiki/docs/testing/align-01.md) e [GROW-FINAL-01](../../../wiki/docs/testing/grow-final-01.md), base ba742f8a. Controlla gli inviluppi pubblicati di tutte le 16 combinazioni e riusa i 4.096 ambienti originari, seme 2603869. In ogni ambiente cambiano solo la politica e il profilo NFS, 128 o 256 KiB a profondità 2 o 4, due worker invariati. Ogni trasferimento è di 264 MiB. L'inviluppo CPU e di rete dipende dalla classe RPC. La soglia descrittiva di 0,01 MiB/s è quella di ALIGN.

| Simulazione | Peggiore, mediana | Migliore, mediana | Divario mediano | p90 divario | Δ mediano del client già più lento | Δ mediano del client già più veloce | Perdite oltre soglia su 16.384 | Peggiore Δ puntuale |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| G512 | 53,74 | 65,84 | 9,05 | 28,69 | 0 | 0 | 0 | 0 |
| W256 | 65,69 | 69,66 | 0,85 | 9,13 | +9,69 | −0,038 | 5.112 | −6,9954 |
| E256 | 61,54 | 70,74 | 7,37 | 20,60 | +6,64 | 0 | 0 | 0 |
| E384 | 66,81 | 70,76 | 0,43 | 8,56 | +10,75 | 0 | 59 | −0,0134 |

Tutte le bande in MiB/s. `levels` seleziona minimo, massimo, divario, divario in percentuale del migliore e deviazione standard fra i quattro profili **prima** di aggregare. `reselected` confronta gli estremi anche se il client cambia posizione. `fixed` segue le identità individuate su G512. Fra ex aequo la tabella usa il delta meno favorevole. Le serie mantengono minimo, p10, mediana, p90 e massimo. Per esempio la riduzione mediana appaiata del divario in E256 è 3,84 MiB/s, diversa dalla differenza fra mediane. Il divario mediano in percentuale scende dal 15,82% all'11,76% con E256 e allo 0,68% con E384.

* E256 restringe il divario oltre 0,01 senza penalizzare alcun profilo in 3.014 ambienti. In 855 il divario aumenta perché un client guadagna più dell'altro. E384 lo restringe senza perdite oltre soglia in 3.572 ambienti, W256 in 1.456. Le due metà dell'archivio conservano l'ordine per divario mediano. E384 0,41 / 0,45, W256 0,84 / 0,86, E256 7,49 / 7,29, G512 9,07 / 9,04. Le metà sono un controllo interno.
* In E384 tutte le 59 perdite coincidono con lavoro storage e costo CPU modellato superiori. Peggior delta con 256 KiB, profondità due, 300 µs CPU per operazione. La massima maggiorazione è circa 0,00114 ms/MiB. Frequenze e coefficienti sono ipotesi e non consentono di riconoscere una differenza di tale entità sul banco.
* Nei 769 arresti della fase storica da 16 a 64 MiB a passi di 64 KiB, E256 anticipa 512 KiB ulteriori in 190 punti ed E384 in 380. Aumento medio 126,50 e 253,00 KiB rispettivamente. W256 riduce di 127,83 KiB in media, al prezzo di più operazioni.

## Quanto costa crescere al primo marcatore idoneo?

`native` isola i tagli precoci su file idoneo lungo e freddo, senza EOF vicino, pressioni o altri ritiri. Primo marcatore ammesso a pagina 32, 64, 96 o 128. È un'ipotesi. Prima concessione larga al marcatore per NATIVE e dopo altre 4.096 pagine per i controlli. La prima emissione larga inizia 128 KiB dopo il primo marcatore di crescita e copre 512 KiB. I richiami successivi avvengono con 128 o 256 KiB residui. La coda considera le pagine richieste al disco oltre il prefisso letto, prima delle fusioni. La lettura termina immediatamente prima del marcatore se il suo offset coincide con la fine esclusiva del prefisso.

| Marcatore p32 | Credito G512 o E256 | NATIVE-G512 o NATIVE-E256 |
|---|---:|---:|
| Stop 128 KiB | 2 invii, 128 KiB oltre | 2 invii, 128 KiB oltre |
| Stop 132 KiB | 3 invii, 252 KiB oltre | 3 invii, 636 KiB oltre |
| Stop 1 MiB | 9 invii, 128 KiB oltre | 4 invii, 256 KiB oltre |
| Stop 16 MiB | 129 invii, 128 KiB oltre | 34 invii, 256 KiB oltre |
| Stop 264 MiB | 626 invii, 256 KiB oltre | 530 invii, 256 KiB oltre |

Nei 4.096 prefissi da 4 KiB a 16 MiB, passo 4 KiB, il costo marginale medio per fase è di 186–192 KiB per NATIVE-G512 e 310–316 KiB per NATIVE-E256. Massimo oltre il prefisso 636 e 764 KiB contro 252 KiB dei controlli. A p32 la coda cresce in 3.072 e 4.064 prefissi rispettivamente. A 264 MiB la fase p64 recupera le 627 emissioni storiche con credito. In tutte le fasi NATIVE risparmia 96 emissioni teoriche se la crescita persiste. I prefissi sono equiponderati, senza distribuzione reale di utilizzo. Mancano frequenza effettiva di ammissione, errori, riuso, lacune della cache, comportamento dopo revoca e verifica dei marcatori nel guest. Le 96 emissioni non sono una previsione di IRQ né di banda.
