import streamlit as st
import pandas as pd
import numpy as np
import math
from fpdf import FPDF
from datetime import datetime
import locale
import collections

# --- CONFIGURAZIONE INIZIALE ---
st.set_page_config(page_title="Configuratore Pack PagineSì", layout="wide")

def format_italian(num):
    try:
        locale.setlocale(locale.LC_ALL, 'it_IT.UTF-8')
        return locale.format_string("%.0f", num, grouping=True)
    except (locale.Error, TypeError):
        return f"{int(num):,}".replace(",", ".")

# --- PARTE 1: PREPARAZIONE DEI DATI ---
@st.cache_data
def prepara_dati(file_listino, file_packs):
    try:
        def clean_price_listino(price):
            if isinstance(price, str):
                price = price.replace('€', '').strip().replace('.', '', price.count('.') - 1).replace(',', '.')
            return pd.to_numeric(price, errors='coerce')

        def clean_price_packs(price):
            if isinstance(price, str):
                price = price.replace('€', '').strip().replace('.', '')
            return pd.to_numeric(price, errors='coerce')

        df_listino = pd.read_csv(file_listino, delimiter=';')
        df_listino.rename(columns={
            'Famiglia': 'famiglia', 'Sigla': 'sigla', 'Prodotto': 'prodotto',
            'Tariffa Anno 1': 'prezzo', 'Tipo Servizio': 'tipo_servizio'
        }, inplace=True)
        df_listino['prezzo'] = df_listino['prezzo'].apply(clean_price_listino)
        df_listino = df_listino[['famiglia', 'sigla', 'prodotto', 'prezzo', 'tipo_servizio']]
        df_listino.dropna(subset=['prezzo', 'sigla'], inplace=True)
        df_listino.drop_duplicates(subset=['sigla'], keep='first', inplace=True)
        servizi_dict = df_listino.set_index('sigla').to_dict('index')

        df_packs = pd.read_csv(file_packs, delimiter=';')
        df_packs.rename(columns={'CODICE PACK ': 'codice_pack', 'PREZZO PACK': 'prezzo_pack'}, inplace=True)
        df_packs['prezzo_pack'] = df_packs['prezzo_pack'].apply(clean_price_packs)
        servizi_col = [col for col in df_packs.columns if 'SERVIZIO' in col and 'INCLUSO' in col]
        df_packs['servizi_inclusi'] = df_packs[servizi_col].apply(lambda row: [s for s in row if pd.notna(s)], axis=1)
        
        return df_packs, servizi_dict, df_listino
    except FileNotFoundError as e:
        st.error(f"Errore: File non trovato -> {e.filename}. Assicurati che i file CSV siano nella stessa cartella.")
        return None, None, None

# --- PARTE 2: CALCOLO PREZZI ---
def calcola_prezzi(pack, servizi_pack_finali, servizi_aggiunti, servizi_dict):
    prezzo_base_pack = pack['prezzo_pack'].iloc[0]
    servizi_pack_originali = [s for s in pack['servizi_inclusi'].iloc[0] if pd.notna(s)]

    costo_aggiuntivo_sostituzioni = 0
    for originale, finale in zip(servizi_pack_originali, servizi_pack_finali):
        if originale != finale:
            prezzo_originale = servizi_dict.get(originale, {}).get('prezzo', 0)
            dettagli_finale = servizi_dict.get(finale, {})
            prezzo_finale = dettagli_finale.get('prezzo', 0)
            differenza = prezzo_finale - prezzo_originale
            if differenza > 0 and dettagli_finale.get('tipo_servizio') == 'P':
                costo_aggiuntivo_sostituzioni += differenza * 0.8
            else:
                costo_aggiuntivo_sostituzioni += differenza

    costo_servizi_extra = 0
    for servizio in servizi_aggiunti:
        dettagli = servizi_dict.get(servizio)
        if not dettagli: continue
        prezzo_listino_servizio = dettagli['prezzo']
        if dettagli.get('tipo_servizio') == 'P':
            costo_servizi_extra += prezzo_listino_servizio * 0.8
        else:
            costo_servizi_extra += prezzo_listino_servizio

    prezzo_finale = prezzo_base_pack + costo_aggiuntivo_sostituzioni + costo_servizi_extra
    valore_listino_post_sostituzione = sum(servizi_dict.get(s, {}).get('prezzo', 0) for s in servizi_pack_finali)
    valore_listino_servizi_extra = sum(servizi_dict.get(s, {}).get('prezzo', 0) for s in servizi_aggiunti)
    prezzo_listino_totale = valore_listino_post_sostituzione + valore_listino_servizi_extra

    return {
        "prezzo_finale_scontato": np.ceil(prezzo_finale),
        "prezzo_listino_totale": np.ceil(prezzo_listino_totale),
        "dettaglio_costi": {
            "base_pack": prezzo_base_pack,
            "sostituzioni": np.ceil(costo_aggiuntivo_sostituzioni),
            "servizi_extra": np.ceil(costo_servizi_extra)
        }
    }

# --- PARTE 3: CREAZIONE PDF ---
class PDF(FPDF):
    def header(self):
        self.image('logo-paginesi.png', 10, 8, 33)
        self.set_font('Arial', 'B', 15)
        self.cell(80)
        self.cell(30, 10, 'Preventivo', 0, 0, 'C')
        self.ln(20)

    def footer(self):
        self.set_y(-15)
        self.set_font('Arial', 'I', 8)
        self.cell(0, 10, f'Pagina {self.page_no()}', 0, 0, 'C')

def crea_pdf(pack_info, nome_cliente, nome_agente, servizi_finali, servizi_aggiunti, risultati, servizi_dict):
    pdf = PDF()
    pdf.add_page()
    pdf.set_font('Arial', '', 12)
    # Imposta la posizione di partenza per il blocco di testo, lasciando spazio per il logo
    y_start = 45 
    pdf.set_xy(10, y_start) 

    # Scrive le informazioni del preventivo in un blocco ordinato
    pdf.cell(0, 10, f"Data: {datetime.now().strftime('%d/%m/%Y')}", 0, 1)
    pdf.cell(0, 10, f"Cliente: {nome_cliente}", 0, 1)
    pdf.cell(0, 10, f"Agente: {nome_agente}", 0, 1)
    pdf.ln(10)
    pdf.set_font('Arial', 'B', 14)
    pdf.cell(0, 10, f"Dettaglio Offerta - Pack: {pack_info['codice_pack'].iloc[0]}", 0, 1)
    pdf.ln(5)
    pdf.set_font('Arial', '', 11)
    for servizio in servizi_finali:
        desc = servizi_dict.get(servizio, {}).get('prodotto', 'N/D')
        pdf.cell(0, 8, f"- {servizio}: {desc}", 0, 1)
    if servizi_aggiunti:
        pdf.ln(5)
        pdf.set_font('Arial', 'B', 12)
        pdf.cell(0, 10, "Servizi Aggiuntivi:", 0, 1)
        pdf.set_font('Arial', '', 11)
        conteggio_servizi = collections.Counter(servizi_aggiunti)
        for servizio, count in conteggio_servizi.items():
            desc = servizi_dict.get(servizio, {}).get('prodotto', 'N/D')
            display_text = f" (x{count})" if count > 1 else ""
            pdf.cell(0, 8, f"- {servizio}{display_text}: {desc}", 0, 1)
    pdf.ln(15)
    pdf.set_font('Arial', 'B', 16)
    prezzo_finale = risultati['prezzo_finale_scontato']
    prezzo_listino = risultati['prezzo_listino_totale']
    pdf.cell(0, 10, f"Prezzo Finale Scontato: Euro {format_italian(prezzo_finale)}", 0, 1)
    pdf.set_font('Arial', '', 12)
    pdf.cell(0, 10, f"(Valore di listino totale: Euro {format_italian(prezzo_listino)})", 0, 1)
    return bytes(pdf.output(dest='S'))

# --- PARTE 4: INTERFACCIA UTENTE (UI) ---
df_packs, servizi_dict, df_listino = prepara_dati('listino_completo_organizzato.csv', 'packs.csv')

if df_packs is not None and servizi_dict is not None:
    st.image('logo-paginesi.png', width=200)
    st.title("Configuratore Offerta PagineSì!")
    if 'servizi_aggiunti' not in st.session_state: st.session_state.servizi_aggiunti = []
    
    col1, col2, col3 = st.columns(3)
    with col1: nome_cliente = st.text_input("Nome Cliente", "Nome Cognome Cliente")
    with col2: nome_agente = st.text_input("Nome Agente", "Nome Cognome Agente")
    with col3:
        pack_options = df_packs['codice_pack'].tolist()
        pack_selezionato_codice = st.selectbox("Seleziona un Pack", pack_options, index=0)
    
    pack_selezionato = df_packs[df_packs['codice_pack'] == pack_selezionato_codice]
    servizi_originali_pack = pack_selezionato['servizi_inclusi'].iloc[0]
    st.markdown("---")
    main_col1, main_col2 = st.columns(2)
    with main_col1:
        st.subheader("Servizi Inclusi nel Pack")
        st.info(f"**Pack:** {pack_selezionato_codice} | **Prezzo Base:** € {format_italian(pack_selezionato['prezzo_pack'].iloc[0])}")
        servizi_pack_finali = list(servizi_originali_pack)
        for i, servizio in enumerate(servizi_originali_pack):
            opzioni_sostituzione = [s for s, d in servizi_dict.items() if d['famiglia'] == servizi_dict[servizio]['famiglia']]
            sostituto_selezionato = st.selectbox(f"Sostituisci '{servizio} - {servizi_dict[servizio]['prodotto']}' con:", options=opzioni_sostituzione, index=opzioni_sostituzione.index(servizio), key=f"sost_{pack_selezionato_codice}_{servizio}")
            if sostituto_selezionato != servizio: servizi_pack_finali[i] = sostituto_selezionato
    
    with main_col2:
        st.subheader("Aggiungi Servizi Extra")
        
        # --- NUOVA SEZIONE: Scelta modalità di aggiunta ---
        add_method = st.radio(
            "Modalità di aggiunta",
            ("Ricerca per Famiglia", "Ricerca per Nome"),
            horizontal=True
        )

        servizio_da_aggiungere = None
        if add_method == "Ricerca per Nome":
            lista_servizi_aggiungibili = sorted(servizi_dict.keys())
            servizio_da_aggiungere = st.selectbox("Digita o seleziona una sigla", lista_servizi_aggiungibili, key="ricerca_nome")
        
        elif add_method == "Ricerca per Famiglia":
            famiglie = sorted(df_listino['famiglia'].unique())
            famiglia_selezionata = st.selectbox("1. Seleziona una Famiglia", famiglie, key="scelta_famiglia")
            if famiglia_selezionata:
                servizi_della_famiglia = sorted(df_listino[df_listino['famiglia'] == famiglia_selezionata]['sigla'].tolist())
                servizio_da_aggiungere = st.selectbox("2. Seleziona un Servizio", servizi_della_famiglia, key="scelta_servizio_famiglia")

        # Logica comune per l'aggiunta del servizio
        if servizio_da_aggiungere:
            is_N_service = '(N)' in servizi_dict[servizio_da_aggiungere]['prodotto']
            quantita = 1
            if is_N_service:
                quantita = st.number_input(f"Quante sigle '{servizio_da_aggiungere}' vuoi aggiungere?", min_value=1, value=1, step=1)
            
            if st.button("Aggiungi Servizio", key="add_serv"):
                for _ in range(quantita):
                    st.session_state.servizi_aggiunti.append(servizio_da_aggiungere)
                st.rerun()

        if st.session_state.servizi_aggiunti:
            st.markdown("**Servizi Aggiunti:**")
            conteggio_servizi = collections.Counter(st.session_state.servizi_aggiunti)
            for serv, count in conteggio_servizi.items():
                dettagli = servizi_dict[serv]
                prezzo_info = ""
                if dettagli['tipo_servizio'] == 'P':
                    prezzo_scontato = np.ceil(dettagli['prezzo'] * 0.8)
                    prezzo_info = f" <span style='color: #28a745; font-size: 0.9em;'>*(Sconto 20% - Prezzo: € {format_italian(prezzo_scontato)})*</span>"
                else:
                    prezzo_pieno = dettagli['prezzo']
                    prezzo_info = f" <span style='color: red; font-size: 0.9em;'>*(Prezzo: € {format_italian(prezzo_pieno)})*</span>"
                
                c1, c2 = st.columns([4,1])
                display_text = f" (x{count})" if count > 1 else ""
                prodotto_testo = f"**{serv}{display_text}** - {dettagli['prodotto']}"
                c1.markdown(f"<div>{prodotto_testo}{prezzo_info}</div>", unsafe_allow_html=True)
                if c2.button("Rimuovi", key=f"rem_{serv}"):
                    st.session_state.servizi_aggiunti.remove(serv)
                    st.rerun()

    # --- PARTE 5: SIDEBAR RIEPILOGO ---
    risultati = calcola_prezzi(pack_selezionato, servizi_pack_finali, st.session_state.servizi_aggiunti, servizi_dict)
    
    st.sidebar.title("Riepilogo e Azioni")

    # --- NUOVO: Pulsante Azzera ---
    if st.sidebar.button("🗑️ Azzera Configurazione"):
        st.session_state.servizi_aggiunti = []
        st.rerun()

    prezzo_finale = risultati['prezzo_finale_scontato']
    prezzo_listino = risultati['prezzo_listino_totale']
    dettaglio = risultati['dettaglio_costi']

    st.sidebar.markdown("##### Prezzo Finale Scontato")
    st.sidebar.markdown(f"<p style='color:green; font-weight:bold; font-size:24px;'>€ {format_italian(prezzo_finale)}</p>", unsafe_allow_html=True)
    st.sidebar.markdown("##### Valore di Listino Totale")
    st.sidebar.markdown(f"<p style='color:red; font-weight:bold; font-size:24px;'>€ {format_italian(prezzo_listino)}</p>", unsafe_allow_html=True)
    
    with st.sidebar.expander("Vedi dettaglio calcolo"):
        st.write(f"Prezzo base del pack: € {format_italian(dettaglio['base_pack'])}")
        st.write(f"Variazione per sostituzioni: € {format_italian(dettaglio['sostituzioni'])}")
        st.write(f"Costo servizi extra: + € {format_italian(dettaglio['servizi_extra'])}")
        st.markdown("---")
        st.write(f"**Totale: € {format_italian(prezzo_finale)}**")
        
    rate_max = 0
    if prezzo_finale >= 180:
        rate_max = min(math.floor(prezzo_finale / 180), 12)
        if rate_max > 1: st.sidebar.metric("N. massimo rate mensili", f"{rate_max}")
            
    st.sidebar.download_button("📄 Scarica Preventivo PDF", data=crea_pdf(pack_selezionato, nome_cliente, nome_agente, servizi_pack_finali, st.session_state.servizi_aggiunti, risultati, servizi_dict), file_name=f"Preventivo_{nome_cliente.replace(' ', '_')}.pdf", mime='application/pdf')
