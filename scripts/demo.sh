#!/usr/bin/env bash
# Scénario de démonstration CarPool : publier -> rechercher -> réserver -> payer -> annuler.
set -e

AUTH=http://127.0.0.1:8000
TRIP=http://127.0.0.1:8001
BOOK=http://127.0.0.1:8002
MSG=http://127.0.0.1:8003
PASS='Covoit-Test-2026'
DRIVER_PHONE=671000001
PASSENGER_PHONE=671000002

# lit un champ dans du JSON reçu sur l'entrée : echo "$json" | field "d['id']"
field() { python3 -c "import sys,json; d=json.load(sys.stdin); print($1)"; }

# expect "description" "valeur obtenue" "valeur attendue"
expect() {
  if [ "$2" = "$3" ]; then echo "  ✔ $1"; else echo "  ✘ $1 : obtenu '$2', attendu '$3'"; exit 1; fi
}

register() {
  curl -s -o /dev/null -X POST $AUTH/api/v1/auth/register/ -H 'Content-Type: application/json' \
    -d "{\"phone_number\":\"$1\",\"password\":\"$PASS\",\"password_confirm\":\"$PASS\",\"account_type\":\"INDIVIDUAL\"}" || true
}
login() {
  curl -s -X POST $AUTH/api/v1/auth/login/ -H 'Content-Type: application/json' \
    -d "{\"phone_number\":\"$1\",\"password\":\"$PASS\"}" | field "d['access']"
}
status_of() { curl -s -o /dev/null -w '%{http_code}' "$@"; }

echo "1. Comptes et connexion"
register $DRIVER_PHONE
register $PASSENGER_PHONE
DRV=$(login $DRIVER_PHONE)
PAS=$(login $PASSENGER_PHONE)
expect "le conducteur a un jeton" "$([ -n "$DRV" ] && echo oui)" "oui"
expect "le passager a un jeton" "$([ -n "$PAS" ] && echo oui)" "oui"

echo "2. Communes"
LOCS=$(curl -s $TRIP/api/v1/locations/)
YDE=$(echo "$LOCS" | field "[x['id'] for x in d if x['name']=='Yaoundé'][0]")
DLA=$(echo "$LOCS" | field "[x['id'] for x in d if x['name']=='Douala'][0]")
echo "  Yaoundé=$YDE  Douala=$DLA"

echo "3. Le conducteur publie un trajet (4 places, 5000 FCFA)"
DEPART=$(python3 -c "from datetime import datetime,timedelta,timezone; print((datetime.now(timezone.utc)+timedelta(days=2)).isoformat())")
TRIP_JSON=$(curl -s -X POST $TRIP/api/v1/trips/ -H "Authorization: Bearer $DRV" -H 'Content-Type: application/json' \
  -d "{\"origin\":$YDE,\"destination\":$DLA,\"departure_at\":\"$DEPART\",\"price_per_seat\":5000,\"seats_total\":4}")
TRIP_ID=$(echo "$TRIP_JSON" | field "d['id']")
expect "trajet créé avec 4 places libres" "$(echo "$TRIP_JSON" | field "d['seats_available']")" "4"

echo "4. Le passager (sans connexion) trouve le trajet en cherchant Yaoundé -> Douala"
FOUND=$(curl -s "$TRIP/api/v1/trips/?origin=$YDE&destination=$DLA" | field "len([t for t in d if t['id']=='$TRIP_ID'])")
expect "le trajet apparaît dans la recherche" "$FOUND" "1"

echo "5. Le passager réserve 2 places"
RES=$(curl -s -X POST $BOOK/api/v1/reservations/ -H "Authorization: Bearer $PAS" -H 'Content-Type: application/json' \
  -d "{\"trip_id\":\"$TRIP_ID\",\"seats\":2}")
RES_ID=$(echo "$RES" | field "d['id']")
expect "réservation en attente de paiement" "$(echo "$RES" | field "d['status']")" "PENDING_PAYMENT"
expect "montant = 2 x 5000" "$(echo "$RES" | field "d['total_amount']")" "10000"
expect "il reste 2 places sur le trajet" "$(curl -s $TRIP/api/v1/trips/$TRIP_ID/ | field "d['seats_available']")" "2"

echo "6. Règles de sécurité et de gestion"
expect "pas de seconde réservation active (409)" \
  "$(status_of -X POST $BOOK/api/v1/reservations/ -H "Authorization: Bearer $PAS" -H 'Content-Type: application/json' -d "{\"trip_id\":\"$TRIP_ID\",\"seats\":1}")" "409"
expect "le conducteur ne réserve pas son trajet (403)" \
  "$(status_of -X POST $BOOK/api/v1/reservations/ -H "Authorization: Bearer $DRV" -H 'Content-Type: application/json' -d "{\"trip_id\":\"$TRIP_ID\",\"seats\":1}")" "403"
expect "le conducteur ne peut pas payer à la place du passager (404)" \
  "$(status_of -X POST $BOOK/api/v1/reservations/$RES_ID/pay/ -H "Authorization: Bearer $DRV")" "404"
expect "le conducteur voit la réservation reçue (200)" \
  "$(status_of $BOOK/api/v1/reservations/$RES_ID/ -H "Authorization: Bearer $DRV")" "200"
register 671000003
PAS3=$(login 671000003)
expect "demander plus de places qu'il n'en reste est refusé (409)" \
  "$(status_of -X POST $BOOK/api/v1/reservations/ -H "Authorization: Bearer $PAS3" -H 'Content-Type: application/json' -d "{\"trip_id\":\"$TRIP_ID\",\"seats\":3}")" "409"
  
echo "7. Paiement simulé"
expect "réservation confirmée" \
  "$(curl -s -X POST $BOOK/api/v1/reservations/$RES_ID/pay/ -H "Authorization: Bearer $PAS" | field "d['status']")" "CONFIRMED"


echo "7b. Messagerie entre le passager et le conducteur"
DRIVER_ID=$(echo "$RES" | field "d['driver_id']")
CONV=$(curl -s -X POST $MSG/api/v1/conversations/ -H "Authorization: Bearer $PAS" -H 'Content-Type: application/json' \
  -d "{\"reservation_id\":\"$RES_ID\"}")
CONV_ID=$(echo "$CONV" | field "d['id']")
expect "le passager ouvre la conversation avec le bon conducteur" \
  "$(echo "$CONV" | field "d['driver_id']")" "$DRIVER_ID"
expect "le passager envoie un message (201)" \
  "$(status_of -X POST $MSG/api/v1/conversations/$CONV_ID/messages/ -H "Authorization: Bearer $PAS" -H 'Content-Type: application/json' -d '{"body":"Bonjour, je serai devant la gare."}')" "201"
expect "le conducteur répond (201)" \
  "$(status_of -X POST $MSG/api/v1/conversations/$CONV_ID/messages/ -H "Authorization: Bearer $DRV" -H 'Content-Type: application/json' -d '{"body":"Parfait, à demain."}')" "201"
expect "le conducteur lit les 2 messages" \
  "$(curl -s $MSG/api/v1/conversations/$CONV_ID/messages/ -H "Authorization: Bearer $DRV" | field "len(d)")" "2"
expect "un étranger ne peut pas lire la conversation (404)" \
  "$(status_of $MSG/api/v1/conversations/$CONV_ID/messages/ -H "Authorization: Bearer $PAS3")" "404"
expect "un étranger ne peut pas y écrire (404)" \
  "$(status_of -X POST $MSG/api/v1/conversations/$CONV_ID/messages/ -H "Authorization: Bearer $PAS3" -H 'Content-Type: application/json' -d '{"body":"intrus"}')" "404"
expect "un étranger ne peut pas ouvrir la conversation d'autrui (404)" \
  "$(status_of -X POST $MSG/api/v1/conversations/ -H "Authorization: Bearer $PAS3" -H 'Content-Type: application/json' -d "{\"reservation_id\":\"$RES_ID\"}")" "404"


echo "8. Annulation : les places sont rendues"
expect "réservation annulée" \
  "$(curl -s -X POST $BOOK/api/v1/reservations/$RES_ID/cancel/ -H "Authorization: Bearer $PAS" | field "d['status']")" "CANCELLED"
expect "les 4 places sont de nouveau libres" "$(curl -s $TRIP/api/v1/trips/$TRIP_ID/ | field "d['seats_available']")" "4"
expect "annuler deux fois est refusé (409)" \
  "$(status_of -X POST $BOOK/api/v1/reservations/$RES_ID/cancel/ -H "Authorization: Bearer $PAS")" "409"

echo
echo "Scénario terminé : tout est OK."