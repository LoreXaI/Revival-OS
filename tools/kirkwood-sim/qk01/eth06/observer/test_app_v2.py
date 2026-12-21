"""Pure in-memory APP-v2 fixtures. No transport, filesystem or clock access."""
import copy
import json
import unittest

if __package__:
    from . import app_v2 as v
else:
    import app_v2 as v


def fixture(phase='aa', dashboard=False):
    result = []
    for i,slot in enumerate(v.schedule()[:v.PHASES[phase]],1):
        start=i*10**10
        end=start+4*v.NS
        busy={'A':300,'B':270,'C':280,'D':260}[slot['arm']]
        def edge(t,ticks,idle):
            return dict(send_ns=t-5_000_000,reply_ns=t+5_000_000,uptime_ns=t,
                        ticks=[ticks,0,0,idle,0,0,0,0])
        frames=[[size,start+j*500_000_000,start+j*500_000_000+450_000_000]
                for j,size in enumerate([8*v.MIB]*6+[v.MIB])]
        delta=dict(total_retrans=0,bytes_retrans=0,total_rto=0,total_rto_recoveries=0,
                   total_rto_time=0)
        tcp=dict(continuous=True,bytes_delta=v.SIZE+2500,retrans_delta=0,
                 bytes_retrans_delta=0,hosts={k:dict(delta=delta.copy()) for k in ('nas','pc')})
        r=dict(slot,id='synthetic-'+str(i),mode='e08-standby',load='solo',profile='solo',
               build_sha256=slot['arm'].lower()*64,
               boot_sha256='1'*64,client_sha256='2'*64,runner_sha256='3'*64,
               raw_sha256=f'{i+999:064x}',status='success',source_kind='synthetic',
               guard_causes=[],cleanup_verified=True,postflight_verified=True,
               transport_verified=True,discovery_verified=True,standby_edges_verified=True,
               md_state='idle',probes='off',provider=None,nfs=None,fit_allowed=False,
               bytes=v.SIZE,sha256=v.FIXTURE,start_ns=start,end_ns=end,frames=frames,
               sink_ns=[f[2]+1 for f in frames],retained_kib=0,tcp=tcp,
               missing_reason={'provider':'probes off'},
               worker=dict(same_pid_start=True,start_ns=start,end_ns=end,cpu_ticks=150,
                           majflt=0,minflt=0,peak_rss_kib=30000),
               before=edge(start-10_000_000,0,0),after=edge(end+10_000_000,busy,400-busy),
               benchmark_dashboard=dashboard,dashboard_count=0,dashboard_requests=0,
               dashboard_errors=0,dashboard_p95_ns=None)
        if dashboard:
            points=[dict(start_ns=t,end_ns=t+220_000_000,ok=True,http_status=200)
                    for t in range(start+150_000_000,end,v.NS)]
            r.update(dashboard_raw=points,dashboard_count=4,dashboard_requests=4,dashboard_p95_ns=220_000_000)
        result.append(r)
    return result


def event(row,side='nas',segments=4,rto=1):
    tcp=row['tcp']
    tcp['hosts'][side]['delta'].update(total_retrans=segments,bytes_retrans=segments*1448,
                                       total_rto=rto,total_rto_recoveries=int(rto>0),
                                       total_rto_time=rto*11)
    if side=='nas':
        tcp.update(retrans_delta=segments,bytes_retrans_delta=segments*1448)


class App(unittest.TestCase):
    def test_calendar(self):
        rows=fixture('end')
        self.assertEqual(''.join(r['arm'] for r in rows),'A'*12+'ABDCBCADCDBADACB'+'AA')
        untouched=copy.deepcopy(rows)
        report=v.reduce_series(rows,'end')
        self.assertEqual(untouched,rows)
        self.assertEqual(report['decision'],'review_required')
        self.assertFalse(report['automatic_promotion'] or report['fit_allowed'] or report['authorizes_load'])
        self.assertIsNone(report['predictive_score'])
        self.assertTrue(report['independent_on_required'])
        self.assertEqual(len(report['contrasts']),6)
        self.assertEqual(report['interaction_ns'],[100_000_000]*4)
        self.assertEqual(report['contrasts']['B-A']['median_saved_busy_ns'],dict(AB=300_000_000,BA=300_000_000))
        self.assertFalse(report['contrasts']['D-B']['above_margin'])
        self.assertTrue(report['contrasts']['B-A']['above_margin'])
        self.assertEqual(json.loads(json.dumps(report,allow_nan=False)),report)

    def test_partial(self):
        for ph in v.PHASES:
            rows=fixture(ph)
            for i in range(len(rows)):
                result=v.reduce_series(rows[:i],ph)
                self.assertEqual(result['decision'],'descriptive_only')
                self.assertNotIn('aa',result)
                self.assertNotIn('contrasts',result)
                self.assertEqual(len(result['unstarted']),len(rows)-i)
        self.assertIn('end_control_pending',v.reduce_series(fixture('ab'),'ab')['issues'])

    def test_censoring(self):
        rows=fixture()
        rows[3].update(status='interrupted',work_completed=False,guard_causes=['timeout'],
                       lower_bound_ns=2*v.NS,bytes_observed=12345)
        result=v.reduce_series(rows[:4])
        self.assertEqual(result['completed'],3)
        self.assertEqual(result['attempted'],4)
        self.assertIsNone(result['interruption']['elapsed_ns'])
        self.assertEqual(result['interruption']['lower_bound_ns'],2*v.NS)
        self.assertNotIn('aa',result)
        with self.assertRaises(ValueError):v.reduce_series(rows)

    def test_network_is_descriptive(self):
        rows=fixture('end')
        base=v.reduce_series(rows,'end')
        for r in rows:
            event(r,segments=49,rto=4)
        event(rows[12],side='pc',segments=98,rto=7)
        event(rows[13],segments=147,rto=10)
        out=v.reduce_series(rows,'end')
        self.assertEqual(base['decision'],out['decision'])
        self.assertEqual(base['aa']['limits'],out['aa']['limits'])
        self.assertEqual(len(out['legacy_retrans_veto_ids']),30)
        self.assertEqual(out['by_phase_arm']['aa-A']['network']['nas']['gets_with_rto'],12)
        self.assertEqual(out['by_phase_arm']['aa-A']['network']['nas']['total_rto'],48)
        first=out['samples'][0]['network']['nas']
        self.assertEqual((first['retrans_segments_per_MiB'],first['retrans_B_per_MiB']),(1,1448))
        comp=out['contrasts']['B-A']
        self.assertEqual(comp['pairs'][0]['network_delta']['nas']['retrans_segments_per_MiB'],2)
        self.assertEqual(comp['pairs'][0]['network_delta']['pc']['total_rto'],-7)
        self.assertEqual(comp['pairs'][0]['network_delta']['nas']['total_rto_time_ms'],66)
        self.assertTrue(comp['above_margin'])
        self.assertEqual(out['issues'],[])

    def test_rare_and_missing(self):
        rows=fixture()
        event(rows[0],side='pc',segments=1,rto=1)
        out=v.reduce_series(rows)
        self.assertEqual(out['legacy_retrans_veto_ids'],[])
        self.assertEqual(out['by_phase_arm']['aa-A']['network']['pc']['gets_with_rto'],1)
        rows[1]['tcp']['hosts']['pc']['delta']['total_rto']=None
        out=v.reduce_series(rows)
        self.assertIn('missing_rto_pc',out['issues'])
        net=out['by_phase_arm']['aa-A']['network']['pc']
        self.assertIsNone(net['total_rto'])
        self.assertEqual(net['rto_observed_gets'],11)
        self.assertEqual(net['spread']['total_rto']['missing'],1)
        self.assertNotIn('aa',out)

    def test_limits(self):
        rows=fixture()
        rows[1]['retained_kib']=8192
        out=v.reduce_series(rows)
        self.assertEqual(len(out['aa']['limits']),8)
        self.assertEqual(out['decision'],'aa_review_required')
        self.assertEqual(out['aa']['limits']['retained_kib']['margin'],8192)
        self.assertEqual(out['aa']['limits']['retained_kib']['second_largest'],0)
        self.assertEqual(out['aa']['limits']['busy_ns']['cap'],300_000_000)
        self.assertEqual(out['aa']['limits']['worker_busy_ns']['cap'],150_000_000)
        self.assertEqual(out['aa']['limits']['elapsed_ns']['cap'],600_000_000)
        self.assertEqual(out['aa']['paired_spread']['application']['retained_kib']['mad'],0)
        rows[1]['retained_kib']+=1
        self.assertEqual(v.reduce_series(rows)['aa']['unstable'],['retained_kib'])

    def test_outlier_exposed(self):
        rows=fixture('end')
        rows[13]['after']['ticks']=[130,0,0,270,0,0,0,0]
        event(rows[13])
        out=v.reduce_series(rows,'end')
        comp=out['contrasts']['B-A']
        self.assertEqual(len(comp['leave_one_out_descriptive']),4)
        self.assertEqual(comp['leave_one_out_descriptive'][0]['median_saved_busy_ns'],300_000_000)
        self.assertEqual(comp['leave_one_out_descriptive'][0]['omitted_rto_exposure']['nas'],[False,True])
        self.assertEqual(comp['n_strictly_above_margin'],4)
        self.assertEqual(len(comp['pairs']),4)

    def test_drift(self):
        rows=fixture('end')
        for r in rows[10:12]:r['retained_kib']=4097
        out=v.reduce_series(rows,'end')
        self.assertEqual(out['aa']['drift_exceeded'],['retained_kib'])
        self.assertNotIn('contrasts',out)
        for i,k in ((25,'within_ab'), (29,'final_pair'), (29,'overall')):
            rows=fixture('end')
            rows[i]['retained_kib']=4097
            self.assertIn('stock_drift_'+k,v.reduce_series(rows,'end')['issues'])

    def test_other_vetoes(self):
        for field,val in [('md_state','check'),('discovery_verified',False),
                          ('standby_edges_verified',False),('provider','Marvell'),
                          ('boot_sha256','f'*64),('raw_sha256',f'{1000:064x}'),
                          ('source_kind','physical'),('pair',True),('bytes',10),
                          ('arm','B'),('benchmark_dashboard',True),('dashboard_p95_ns',0)]:
            with self.subTest(field=field):
                rows=fixture()
                rows[1][field]=val
                with self.assertRaises(ValueError):v.reduce_series(rows)
        rows=fixture()
        rows[0]['worker']['majflt']=1
        self.assertIn('major_fault',v.reduce_series(rows)['issues'])
        rows=fixture()
        rows[0]['tcp']['retrans_delta']=1
        with self.assertRaises(ValueError):v.reduce_series(rows)

    def test_dashboard(self):
        rows=fixture(dashboard=True)
        for r in rows:
            # Final reply crosses the trace end; the request still counts.
            r['dashboard_raw'][-1]['end_ns']=r['end_ns']+1
            r['dashboard_p95_ns']=850_000_001
        out=v.reduce_series(rows,dashboard=True)
        self.assertEqual(out['decision'],'aa_review_required')
        self.assertEqual(len(out['aa']['limits']),9)
        self.assertEqual(out['aa']['limits']['dashboard_p95_ns']['cap'],500_000_000)
        with self.assertRaises(ValueError):v.reduce_series(rows,dashboard=False)
        row=rows[0]
        row['dashboard_raw'][0].update(ok=False,http_status=500)
        row['dashboard_errors']=1
        self.assertIn('dashboard_coverage',v.reduce_series(rows,dashboard=True)['issues'])

    def test_service_excursion(self):
        rows=fixture('end')
        rows[13]['retained_kib']=5000
        out=v.reduce_series(rows,'end')
        self.assertTrue(out['contrasts']['B-A']['adverse'])
        self.assertEqual(out['contrasts']['B-A']['pairs'][0]['adverse'],['retained_kib'])


if __name__=='__main__':unittest.main()
