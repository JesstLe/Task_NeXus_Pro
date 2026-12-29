"""Build a reproducible, limited particle birth schedule from exported parameters.

This is an offline parameter-based preview, not Unity's random generator or full
particle solver. Serialized geometry, velocity, color-over-life and renderer
modules stay in particles.json for a renderer to implement explicitly.
"""
from __future__ import annotations
import bisect
import collections
import json
import math
import random
from animation_research import OUT, read, write

DURATION=4.0
SEED=2312127

def curve_eval(curve,t):
    keys=curve['m_Curve']
    if not keys: return 0.0
    if any(k.get('weightedMode',0) for k in keys):
        raise ValueError('weighted tangent not implemented')
    if t<=keys[0]['time']: return keys[0]['value']
    if t>=keys[-1]['time']: return keys[-1]['value']
    i=bisect.bisect_right([k['time'] for k in keys],t)-1
    a,b=keys[i:i+2];dt=b['time']-a['time'];u=(t-a['time'])/dt
    if not math.isfinite(a['outSlope']): return a['value']
    return (2*u**3-3*u*u+1)*a['value']+(u**3-2*u*u+u)*dt*a['outSlope']+(-2*u**3+3*u*u)*b['value']+(u**3-u*u)*dt*b['inSlope']

def mm(curve,t,fraction):
    mode=curve['minMaxState'];scale=curve['scalar']
    if mode==0: return scale
    if mode==3: return curve['minScalar']+(scale-curve['minScalar'])*fraction
    if mode==1: return scale*curve_eval(curve['maxCurve'],t)
    if mode==2:
        a=curve_eval(curve['minCurve'],t);b=curve_eval(curve['maxCurve'],t)
        return scale*(a+(b-a)*fraction)
    raise ValueError(mode)

def initial_color(c,rng):
    mode=c['minMaxState']
    if mode==0:return c['maxColor']
    if mode==2:
        f=rng.random();return {k:c['minColor'][k]+(c['maxColor'][k]-c['minColor'][k])*f for k in 'rgba'}
    # Random gradient mode is preserved, not guessed; no sample color generated.
    return None

def main():
    particles=read(OUT/'particles.json');nodes=read(OUT/'nodes.json')
    node_map={(n['cab'],n['transform_id']):n for n in nodes}
    def active(n):
        if not n['active']:return False
        p=node_map.get((n['cab'],n['parent_transform_id']))
        return active(p) if p else True
    systems=[]
    for p in particles:
        t=p['tree'];e=t['EmissionModule'];init=t['InitialModule'];rate=e['rateOverTime'];pid=p['identity']['path_id']
        rng=random.Random(SEED ^ int(pid));length=t['lengthInSec'];delay=mm(t['startDelay'],0,0.5)
        assert length>0 and e['rateOverDistance']['scalar']==0
        # All selected rate modes are constant/two constants; choose midpoint
        # for the optional demo while retaining the exact admissible interval.
        assert rate['minMaxState'] in [0,3]
        rate_bounds=[mm(rate,0,0),mm(rate,0,1)];rate_mid=mm(rate,0,0.5)
        local_end=max(0.0,(DURATION-delay)*t['simulationSpeed'])
        if not t['looping']:local_end=min(local_end,length)
        births=[]
        if e['enabled'] and rate_mid>0:
            for i in range(1,math.floor(local_end*rate_mid+1e-7)+1):births.append((i/rate_mid,'rate'))
        if e['enabled']:
            loops=math.ceil(local_end/length) if t['looping'] else 1
            for loop in range(loops):
                for burst in e['m_Bursts']:
                    assert burst['countCurve']['minMaxState']==0
                    for cycle in range(burst['cycleCount']):
                        time=loop*length+burst['time']+cycle*burst['repeatInterval']
                        if time>local_end or rng.random()>burst['probability']:continue
                        births.extend([(time,'burst')]*round(mm(burst['countCurve'],time/length,0.5)))
        births.sort();events=[];alive=[];limited=0;unsupported=[]
        if init['startColor']['minMaxState'] not in [0,2]:
            unsupported.append('startColor mode '+str(init['startColor']['minMaxState'])+': retained in particles.json, sampled color is null')
        for time,source in births:
            alive=[a for a in alive if a>time]
            if len(alive)>=init['maxNumParticles']:limited+=1;continue
            normalized=(time%length)/length
            vals={}
            for field in ['startLifetime','startSpeed','startSize','startSizeY','startSizeZ','startRotationX','startRotationY','startRotation']:
                try: vals[field]=mm(init[field],normalized,rng.random())
                except ValueError as exc: vals[field]=None;unsupported.append(field+': '+str(exc))
            if vals['startLifetime'] is None:continue
            alive.append(time+vals['startLifetime'])
            events.append({'time':delay+time/t['simulationSpeed'],'source':source,'parameters':vals,'color_rgba':initial_color(init['startColor'],rng)})
        systems.append({'identity':p['identity'],'node':p['node'],'active_in_hierarchy':active(p['node']),'play_on_awake':t['playOnAwake'],'emission_enabled':e['enabled'],'duration':length,'looping':t['looping'],'start_delay':delay,'simulation_speed':t['simulationSpeed'],'rate_bounds':rate_bounds,'preview_rate':rate_mid,'max_particles':init['maxNumParticles'],'events':events,'dropped_by_max_particles':limited,'unsupported':sorted(set(unsupported)),'shape':t['ShapeModule'],'renderer_modes':[r['tree']['m_RenderMode'] for r in p['renderers']]})
    result={'duration':DURATION,'seed':SEED,'status':'limited offline parameter preview','assumptions':['conditional playback from emitter activation at t=0; not proof of game activation','two-constant rate uses midpoint; initial values use independent reproducible Python random samples','does not reproduce Unity random sequence, emission accumulator phase, prewarm, subemitters, shape sampling, velocity, collisions, noise or shader rendering','inactive emitters are recorded but must not be auto-played; schedule is conditional'],'systems':systems}
    write('emission-preview.json',result)
    print(json.dumps({'systems':len(systems),'scheduled_births':sum(len(s['events']) for s in systems),'active_systems':sum(s['active_in_hierarchy'] for s in systems),'unsupported':dict(collections.Counter(u for s in systems for u in s['unsupported']))},indent=2))

if __name__=='__main__':main()
