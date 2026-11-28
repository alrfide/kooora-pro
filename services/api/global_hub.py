"""Global football data hub over canonical identities and reviewed transfer records."""
from __future__ import annotations
import time
from datetime import date
from services.api.persistence import CanonicalStore


class GlobalDataHub:
    def __init__(self, database_path=None, *, backend=None, dsn=None):
        self.store = CanonicalStore(database_path, backend=backend, dsn=dsn)

    def search(self, entity_type, query='', limit=50, offset=0, team_id=None, league_id=None):
        if entity_type not in {'league','team','player'}:
            raise ValueError('entity_type must be league, team or player')
        items,total=self.store.search_entities(entity_type,query,limit,offset)
        if entity_type == 'player' and (team_id or league_id):
            matching=self.store.search_transfer_player_ids(team_id,league_id)
            items=[item for item in items if item['id'] in matching]
            total=len(items)
        return {'items':items,'total':total,'limit':max(1,min(int(limit),100)),
                'offset':max(0,int(offset)),'entity_type':entity_type,
                'filters':{'team_id':team_id,'league_id':league_id}}

    def profile(self, entity_type, entity_id):
        if entity_type not in {'league','team','player'}:
            raise ValueError('entity_type must be league, team or player')
        item=self.store.get_entity(entity_type,entity_id)
        if item is None:return None
        item['data_completeness']={
            'has_attributes':bool(item.get('attributes')),
            'source_count':len(item.get('sources',[])),
            'last_seen_at':max((x['last_seen_at'] for x in item.get('sources',[])),default=None)
        }
        if entity_type=='player':
            item['transfers']=self.transfers(player_id=entity_id)
        return item

    def record_transfer(self, record):
        if not isinstance(record,dict):raise ValueError('transfer must be an object')
        player_id=str(record.get('player_id') or '').strip()
        source=str(record.get('source') or '').strip()
        reference=str(record.get('source_reference') or '').strip()
        effective=str(record.get('effective_date') or '').strip()
        transfer_type=str(record.get('transfer_type') or 'unknown').strip().lower()
        if transfer_type not in {'permanent','loan','free','unknown'}:
            raise ValueError('transfer_type must be permanent, loan, free or unknown')
        if not all((player_id,source,reference,effective)):
            raise ValueError('player_id, source, source_reference and effective_date are required')
        try: date.fromisoformat(effective)
        except ValueError: raise ValueError('effective_date must use YYYY-MM-DD')
        player=self.store.get_entity('player',player_id)
        if not player:raise ValueError('canonical player not found')
        from_id=record.get('from_team_id'); to_id=record.get('to_team_id')
        if from_id and not self.store.get_entity('team',str(from_id)):raise ValueError('from_team_id is not a canonical team')
        if to_id and not self.store.get_entity('team',str(to_id)):raise ValueError('to_team_id is not a canonical team')
        league_id=record.get('league_id')
        if league_id and not self.store.get_entity('league',str(league_id)):raise ValueError('league_id is not a canonical league')
        if from_id and to_id and str(from_id)==str(to_id):raise ValueError('from and to teams must differ')
        return self.store.upsert_transfer({
            'player_id':player_id,'from_team_id':str(from_id) if from_id else None,
            'to_team_id':str(to_id) if to_id else None,'effective_date':effective,
            'transfer_type':transfer_type,'source':source,'source_reference':reference,
            'notes':record.get('notes') or '', 'league_id':str(league_id) if league_id else None,
            'created_at':int(time.time())})

    def transfers(self, player_id=None, limit=50, team_id=None, league_id=None, transfer_type=None):
        if transfer_type and transfer_type not in {'permanent','loan','free','unknown'}:
            raise ValueError('invalid transfer_type')
        return self.store.list_transfers(player_id,limit,team_id,league_id,transfer_type)

    def career(self, player_id):
        player=self.store.get_entity('player',player_id)
        if not player:return None
        records=self.transfers(player_id=player_id,limit=100)
        records.sort(key=lambda row:(row['effective_date'],row['created_at']))
        timeline=[]
        for row in records:
            timeline.append({'date':row['effective_date'],'from_team_id':row['from_team_id'],
                'from_team':row['from_team'],'to_team_id':row['to_team_id'],'to_team':row['to_team'],
                'type':row['transfer_type'],'league_id':row.get('league_id'),
                'league':row.get('league_name'),'source':row['source'],
                'source_reference':row['source_reference']})
        return {'player_id':player_id,'player':player['display_name'],'transfers':timeline,
                'clubs':list(dict.fromkeys([x for row in timeline for x in (row['from_team'],row['to_team']) if x])),
                'source':'reviewed-transfer-records','complete_career_verified':False}

    def team_transfer_stats(self, team_id):
        team=self.store.get_entity('team',team_id)
        if not team:return None
        return {'team_id':team_id,'team':team['display_name'],
                **self.store.transfer_stats(team_id),
                'source':'reviewed-transfer-records','verified_complete_window':False}
