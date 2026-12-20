# Banco di prova del livello massimo

*Metodo, risultati e limiti delle prove fatte il 20 dicembre 2026 prima della versione 2.0. I dati sono in
`docs/dati/`: misure per documento (`confronto_11_documenti.csv`), confronto appaiato (`statistica_appaiata.csv`),
le 27 combinazioni di soglie provate sull'insieme 1 (`griglia_insieme1.csv`) e i tempi dei motori (`tempi.csv`).*

## 1. Domanda

Il livello massimo (quattro letture OCR confrontate parola per parola) dà un testo più fedele del livello accurato
(MinerU più una seconda lettura che elenca in fondo i passi forse saltati), senza aggiungere errori? Quanto costa in
tempo?

## 2. Materiale

- **66 pagine scansionate simulate di 11 documenti**: 5 articoli scientifici ad accesso aperto (riferimento: l'XML
  redazionale dell'articolo) e 6 gruppi di pagine di tre linee guida di cardiologia dello sport, 4 in italiano
  (riferimento: lo strato di testo del PDF originale, più la trascrizione a mano di una tabella e di un diagramma
  disegnati come immagini). Le scansioni sono PDF solo immagine a 300 dpi ottenuti dai PDF digitali con i difetti
  di uno scanner da ufficio (pagina storta fino a 0,7 gradi, rumore, leggera sfocatura, compressione JPEG), con semi
  fissi. I testi delle linee guida non sono pubblicati in questo repository.
- **Insieme 1** (25 pagine, 5 documenti): taratura delle soglie. **Insieme 2** (41 pagine, 6 documenti): conferma.
- Letture: MinerU 4.4.6, Docling 2.159.1 + RapidOCR 3.10.1, LightOnOCR-2-1B (MLX), Marker 2.2.1, eseguite una volta
  sola, una dopo l'altra, su un Mac con Apple M2 e 16 GB; ogni lettura è stata salvata. Le due uscite confrontate sono state ricostruite dalle
  stesse letture: livello massimo = riconciliazione in modo «correggi» più il testo delle figure; livello accurato =
  testo di MinerU più l'elenco della seconda lettura.

## 3. Misure

| Misura | Definizione |
|---|---|
| testo | articoli: richiamo dei 4-grammi del corpo e del riassunto; linee guida: richiamo delle parole (multinsieme) |
| W_prec | precisione delle parole (multinsieme) rispetto a tutto il riferimento |
| righe | quota delle righe di tabella del riferimento ritrovate intere |
| numeri | richiamo delle parole che contengono cifre |
| accenti | parole accentate del riferimento ritrovate (documenti italiani con almeno 20 parole accentate) |
| figura, grafico | richiamo dei 4-grammi del diagramma ESC (Figura 9); richiamo dei numeri dei grafici ESC |
| passi aggiunti | giusti se almeno l'80% delle loro parole riempie un vuoto reale del testo guida |
| correzioni | ogni parola cambiata giudicata su una finestra di 10 parole allineata al riferimento |
| segnalazioni | segni ⚠ per pagina nel modo «solo segnala» |

Prima del calcolo sono tolte, in entrambe le uscite, le etichette scritte dalla skill: intestazioni dei blocchi
aggiunti, intestazioni del testo delle figure, titolo della sezione dei passi forse mancanti, segni ⚠.

## 4. Taratura sull'insieme 1

Griglia di 27 combinazioni (parole minime di un passo 4, 6 o 8; accordo fra due letture 0,4, 0,5 o 0,6; quota per
dire «già presente altrove» 0,7, 0,8 o 0,9), con criterio fissato prima: testo più alto, precisione non più di 0,005
sotto il livello accurato, zero correzioni sbagliate, al massimo 3 segnalazioni per pagina.

Tutte le 27 combinazioni danno lo stesso risultato: un passo aggiunto (giusto), nessuna correzione, 6 segnalazioni su
25 pagine. Sull'insieme 1 i motori discordano di rado, quindi le soglie non si possono stimare: restano quelle scelte
a priori (6; 0,5; 0,8) e tutte e quattro le regole restano accese.

## 5. Risultati per documento

| Documento | Ins. | Pagine | Testo M / A | W_prec M / A | Righe M / A | Numeri M / A | Altro | Passi aggiunti | ⚠ |
|---|---|---|---|---|---|---|---|---|---|
| Articolo A | 1 | 8 | 0,999 / 0,999 | 0,981 / 0,981 | 0,680 / 0,680 | 0,641 / 0,641 | | 0 | 0 |
| Articolo B | 1 | 10 | 0,998 / 0,998 | 0,946 / 0,946 | 0,815 / 0,815 | 0,768 / 0,768 | | 0 | 5 |
| ESC pp. 15, 38, 55 | 1 | 3 | 0,922 / 0,922 | 0,944 / 0,943 | 0,833 / 0,250 | 0,801 / 0,801 | figura 0,978 / 0,692 | 0 | 0 |
| COCIS pp. 14, 27, 51 | 1 | 3 | 0,925 / 0,941 | 0,970 / 0,966 | 0,667 / 0,667 | 0,688 / 0,750 | accenti 0,864 / 0,909 | 1 giusto | 1 |
| FMSI p. 2 | 1 | 1 | 0,984 / 0,984 | 0,998 / 0,998 | 0,125 / 0,125 | 0,970 / 0,970 | accenti 0,971 / 0,971 | 0 | 0 |
| Articolo C | 2 | 12 | 0,947 / 0,947 | 0,968 / 0,967 | 0,718 / 0,718 | 0,875 / 0,876 | | 1 giusto | 5 |
| Articolo D | 2 | 14 | 0,995 / 0,995 | 0,954 / 0,954 | 1,000 / 1,000 | 0,597 / 0,597 | | 0 | 6 |
| Articolo E | 2 | 6 | 0,999 / 0,999 | 0,974 / 0,973 | | 0,658 / 0,658 | | 1 giusto | 1 |
| ESC pp. 16, 33, 41 | 2 | 3 | 0,962 / 0,912 | 0,983 / 0,977 | 0,389 / 0,389 | 0,928 / 0,696 | grafico 1,000 / 0,679 | 0 | 0 |
| COCIS pp. 40, 42, 43, 45 | 2 | 4 | 0,943 / 0,943 | 0,982 / 0,982 | 0,550 / 0,550 | 0,538 / 0,538 | accenti 0,956 / 0,956 | 0 | 0 |
| FMSI pp. 34-35 | 2 | 2 | 0,971 / 0,971 | 0,971 / 0,971 | 0,500 / 0,500 | 0,549 / 0,549 | accenti 0,980 / 0,980 | 0 | 0 |

M = livello massimo, A = livello accurato.

Confronto appaiato sugli 11 documenti (meglio / pari / peggio per il livello massimo):

| Misura | Meglio | Pari | Peggio | Differenza media | Wilcoxon |
|---|---|---|---|---|---|
| testo | 1 | 9 | 1 | +0,003 | p = 1,0 |
| W_prec | 6 | 5 | 0 | +0,001 | p = 0,031 |
| righe | 1 | 9 | 0 | +0,058 | p = 1,0 |
| numeri | 1 | 8 | 2 | +0,015 | p = 1,0 |
| accenti (4 documenti) | 0 | 3 | 1 | −0,011 | p = 1,0 |
| figura e grafici (3 misure, ESC) | 2 | 1 | 0 | | |

- **Dove il livello massimo guadagna**: il testo dentro figure e grafici (diagramma ESC da 0,69 a 0,98, numeri del
  grafico ESC p. 16 da 0,68 a 1,00), quindi anche righe e numeri di quelle pagine.
- **La domanda che MinerU salta** (questionario COCIS, morte improvvisa in famiglia): il livello massimo la
  inserisce intera al suo posto; il livello accurato la elenca in fondo. Il richiamo più basso del livello massimo su
  quel documento viene dal titolo corrente della pagina, che il livello accurato elenca fra i passi forse mancanti e
  che il riferimento contiene: il livello massimo non inserisce mai i titoli correnti. È una riga sola, ma contiene
  l'anno 2023 e la parola «idoneità»: spiega da sola anche i numeri (−0,062, cioè 1 parola su 16) e gli accenti
  (−0,045, 1 parola su 22) più bassi di quel documento.
- **Errori**: 3 passi aggiunti in tutto, tutti giusti (la domanda COCIS, l'intestazione di un giornale, una nota di
  licenza); nessun accento corretto, perché nessuna parola ne aveva bisogno con due letture concordi; 18 segnalazioni
  su 66 pagine (0,27 per pagina), quasi tutte su numeri scritti accanto alle figure che solo MinerU ha letto.
- Con 6 coppie diverse da zero il valore di p minimo possibile è 0,031: la precisione del livello massimo è un poco
  più alta in modo coerente, ma la differenza è di un millesimo.

## 6. Tempi

| Motore | Secondi per pagina | Secondi per figura |
|---|---|---|
| MinerU 4.4.6 | 19,9 | |
| Docling + RapidOCR | 5,1 | |
| LightOnOCR-2 | 45,9 | 23,0 |
| Marker 2.2.1 | 1,1 | 0,8 |

Somma delle letture: livello veloce circa 5 s per pagina; livello accurato circa 25 s; livello massimo circa 72 s
per pagina più circa 24 s per figura. Le 66 pagine del banco (36 figure) hanno richiesto 93 minuti in tutto.

Una conversione completa al livello massimo, misurata nelle prove finali, costa di più della somma delle letture:
l'articolo A (8 pagine, 11 figure) ha richiesto 958 s, cioè 16 minuti, contro 814 s delle sole letture nel banco; il
resto va in avvio dei motori, preparazione delle pagine e confronto. Il motore più grande ha usato 3,4 GB di memoria.
In pratica: circa 2 minuti per pagina di articolo con figure.

## 7. Regole cambiate durante le prove

I difetti sono stati trovati guardando le uscite vere; ognuno è stato riprodotto con una prova automatica prima di
correggerlo.

1. La copia da inserire si sceglie fra le letture senza ripetizioni interne: Docling scrive una cella unita in ogni
   colonna, quindi la domanda COCIS compariva due volte.
2. Un passo con gli estremi decisi dal solo allineamento comincia all'inizio della sua frase o cella e si ferma prima
   della cella seguente: la domanda COCIS veniva inserita senza le prime otto parole.
3. Un frammento più corto di 6 parole non viene allargato alla frase (trovato sull'insieme 2: un solo simbolo, β,
   faceva reinserire una frase intera).
4. Il segnaposto delle immagini con la parola «image» che LightOnOCR scrive dopo ogni figura non entra nel confronto
   (insieme 2: una didascalia veniva inserita due volte).
5. Il testo di una figura cambia solo con due letture leggibili che concordano almeno in parte (insieme 2: su un
   tracciato ECG LightOnOCR descriveva la fotografia di una roccia che non c'è).

Le regole 3, 4 e 5 sono nate da documenti dell'insieme 2: per queste la conferma sull'insieme 2 non è indipendente.

## 8. Prove finali sul Mac

| Prova | Esito |
|---|---|
| Livello massimo su una pagina di prova, con la rete e dentro un recinto di macOS che vieta ogni connessione (`sandbox-exec`) | stesso Markdown, codice 0 |
| Ognuno dei quattro motori fatto fallire a turno | codice 5; la scheda nomina il motore mancante (4 su 4) |
| Immagine PNG, foto HEIC, PDF misto (digitale, scansione, digitale) ai livelli veloce e accurato; PDF misto al livello massimo | codice 0; pagine nell'ordine giusto |
| Scansione con lo strato OCR dello scanner | livello accurato riuscito (OCR rifatto); al livello veloce AnyDoc rifiutava la pagina (codice 3): corretto, ora Docling legge lo strato esistente |
| Articolo A al livello massimo | 958 s, 3,4 GB di memoria al massimo, codice 0 |
| 7 PDF digitali (da 6 a 162 pagine), nuova versione contro versione installata | identici byte per byte |
| 2 scansioni al livello accurato, nuova versione contro versione installata | identiche byte per byte |
| Skill installata, prima e dopo le prove | invariata |

## 9. Limiti

- Pochi documenti (11) e una sola omissione vera di MinerU: le soglie non sono stimate dai dati.
- Scansioni simulate da PDF digitali: niente pagine piegate, macchie, timbri o scrittura a mano.
- Riferimenti imperfetti: lo strato di testo delle linee guida contiene i titoli correnti; l'XML degli articoli non
  contiene il testo dentro le figure, quindi il testo delle figure conta come imprecisione.
- Le correzioni degli accenti non sono state messe alla prova: non ne è servita nessuna.
- Per la maggior parte delle segnalazioni non si può dire dal riferimento se il numero segnalato era giusto.
- Tempi misurati su un solo Mac (M2, 16 GB).
