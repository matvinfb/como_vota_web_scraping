import requests
import argparse
import json
import os
from supabase import create_client, Client
from dotenv import load_dotenv
from pathlib import Path
from datetime import datetime

id_proposition = 2358548
id_voting = "2358548-89"
description = "\"Aprovado pela Câmara na terça (9), texto prevê a redução de penas dos envolvidos na tentativa de golpe de Estado\" - CNN Brasil"

# USE EXAMPLE
# python script.py \
#   --proposition-id 2358548 \
#   --voting-id "2358548-89" \
#   --description "Aprovado pela Câmara na terça (9), texto prevê a redução de penas dos envolvidos na tentativa de golpe de Estado - CNN Brasil"


load_dotenv()

url = os.getenv('SUPABASE_URL')
key = os.getenv('SUPABASE_KEY')

supabase: Client = create_client(url, key)

parser = argparse.ArgumentParser(description='Fetch and insert bill voting data.')
parser.add_argument('--proposition-id', type=int, required=True, help='The ID of the proposition (e.g., 2358548)')
parser.add_argument('--voting-id', type=str, required=True, help='The ID of the voting session (e.g., "2358548-89")')
parser.add_argument('--description', type=str, required=True, help='Description of the bill')
args = parser.parse_args()

id_proposition = args.proposition_id
id_voting = args.voting_id
description = args.description

# =======================================================================
# FETCH DATA FROM https://dadosabertos.camara.leg.br/api/v2/
# =======================================================================

baseURL = 'https://dadosabertos.camara.leg.br/api/v2/'


def req(path):
    requestURI = (baseURL+path)
    response = requests.get(requestURI)
    response.raise_for_status()
    print(requestURI)
    return response.json()


dataBillJson = req(('/proposicoes/%d' % id_proposition))
dataVotingSessionJson = req(('votacoes/% s' % id_voting))
dataVotesJson = req(('votacoes/% s/votos' % id_voting))
dataAuthor = [e for e in req(dataBillJson['dados']['uriAutores'].replace(
    baseURL, ''))['dados'] if e['ordemAssinatura'] == 1]
fullDataAuthor = req(dataAuthor[0]['uri'].replace(baseURL, ''))
dataRapporteur = req(
    dataBillJson['dados']['statusProposicao']['uriUltimoRelator'].replace(baseURL, ''))

# =======================================================================
# END FETCH DATA FROM https://dadosabertos.camara.leg.br/api/v2/
# =======================================================================

# =======================================================================
# START DATA EXTRACTION
# =======================================================================

bill_number = f"PL {dataBillJson['dados']['numero']}/{dataBillJson['dados']['ano']}"
creation_date = datetime.strptime(
    dataBillJson['dados']['dataApresentacao'], '%Y-%m-%dT%H:%M')
voting_date = datetime.strptime(
    dataVotingSessionJson['dados']['data'], '%Y-%m-%d')
author = fullDataAuthor['dados']['ultimoStatus']['nome']
author_party = fullDataAuthor['dados']['ultimoStatus']['siglaPartido']
author_state = fullDataAuthor['dados']['ultimoStatus']['siglaUf']
rapporteur = dataRapporteur['dados']['ultimoStatus']['nome']
rapporteur_party = dataRapporteur['dados']['ultimoStatus']['siglaPartido']
rapporteur_state = dataRapporteur['dados']['ultimoStatus']['siglaUf']

# =======================================================================
# END DATA EXTRACTION
# =======================================================================

# =======================================================================
# START DEPUTIES UPSERT
# =======================================================================

# Use a dictionary to deduplicate deputies from the current vote list
dptsToInsert = {}
for i in dataVotesJson['dados']:
    d_id = i['deputado_']['id']
    if d_id not in dptsToInsert:
        dptsToInsert[d_id] = {'id': d_id,
                              'name': i['deputado_']['nome'],
                              'party_acronym': i['deputado_']['siglaPartido'],
                              'state_acronym': i['deputado_']['siglaUf'],
                              'url_photo': i['deputado_']['urlFoto'],
                              'email': i['deputado_']['email']}

if (len(dptsToInsert) > 0):
    dptsInsertionResponse = (
        supabase.table("deputies")
        .upsert(list(dptsToInsert.values()))
        .execute()
    )
    print('Deputados inseridos com sucesso')

# =======================================================================
# END DEPUTIES UPSERT
# =======================================================================

# =======================================================================
# START BILL INSERTION
# =======================================================================

billInsertionResponse = (
    supabase.table("bill")
    .insert({'id_proposition': id_proposition,
             'description': description,
             'votation_id': id_voting,
             'bill_number': bill_number,
             'rapporteur_name': rapporteur,
             'creation_date': creation_date.strftime('%Y-%m-%d'),
             'voting_date': voting_date.strftime('%Y-%m-%d'),
             'rapporteur_party': rapporteur_party,
             'rapporteur_state': rapporteur_state,
             'author_name': author,
             'author_party': author_party,
             'author_state': author_state})
    .execute()
)

print('Proposição inserida com sucesso')

# =======================================================================
# END BILL INSERTION
# =======================================================================

# =======================================================================
# START VOTES INSERTION
# =======================================================================

votesToInsert = []
for vote in dataVotesJson['dados']:
    votesToInsert.append(
        {'deputy_id': vote['deputado_']['id'], 'votation_id': id_voting, 'vote_type': vote['tipoVoto']})

votingInsertionResponse = (supabase.table(
    'votes').insert(votesToInsert).execute())
print('Votos inseridos com sucesso')

# =======================================================================
# END VOTES INSERTION
# =======================================================================
