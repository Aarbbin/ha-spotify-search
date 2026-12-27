import asyncio, sys, json
sys.path.insert(0,'/mnt/project-files/spotify-search/custom_components')
from aiohttp import web, ClientSession
from spotify_search.api import SpotifySearchClient, SpotifyAuthError, SpotifyError
calls={'token':0,'search':0}
async def token(req):
    calls['token']+=1
    if req.headers.get('Authorization')!='Basic aWQ6c2Vj': return web.json_response({'error':'invalid_client'},status=400)
    return web.json_response({'access_token':f'T{calls["token"]}','expires_in':3600})
async def search(req):
    calls['search']+=1
    if calls['search']==1: return web.json_response({},status=401)
    if req.query['limit']=='10' and req.query.get('q')=='cap': return web.json_response({'error':'Invalid limit'},status=400)
    if req.query.get('q')=='busy': return web.json_response({},status=429,headers={'Retry-After':'30'})
    assert req.query['market']=='GB'
    return web.json_response({'tracks':{'items':[{'id':'t1','name':'Song','uri':'spotify:track:t1','external_urls':{'spotify':'https://open.spotify.com/track/t1'},'artists':[{'name':'A'}],'album':{'name':'Alb','images':[{'url':'big','width':640},{'url':'mid','width':300},{'url':'small','width':64}]}}]},
      'playlists':{'items':[None,{'id':'p1','name':'PL','uri':'spotify:playlist:p1','external_urls':{'spotify':'https://open.spotify.com/playlist/p1'},'owner':{'display_name':'Spotify'},'images':[{'url':'only','width':None}],'tracks':{'total':50}}]},'limit_seen':req.query['limit']})
async def main():
    app=web.Application(); app.router.add_post('/token',token); app.router.add_get('/v1/search',search)
    r=web.AppRunner(app); await r.setup(); s=web.TCPSite(r,'127.0.0.1',8765); await s.start()
    async with ClientSession() as sess:
        bad=SpotifySearchClient(sess,'x','y','GB','http://127.0.0.1:8765/token','http://127.0.0.1:8765/v1')
        try: await bad.validate(); print('FAIL no auth error')
        except SpotifyAuthError as e: print('auth error ok:',e)
        c=SpotifySearchClient(sess,'id','sec','GB','http://127.0.0.1:8765/token','http://127.0.0.1:8765/v1')
        res=await c.search('christmas',['track','playlist'],10)
        print(json.dumps(res)[:400]); print('tokens',calls)
        res=await c.search('cap',['track'],10); print('cap ok', len(res['tracks']))
        try: await c.search('busy',['track'],5); print('FAIL')
        except SpotifyError as e: print('busy ok:',e)
    await r.cleanup()
asyncio.run(main())
