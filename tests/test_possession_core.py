import unittest
from scripts.possession_core import possessions
class PossessionTests(unittest.TestCase):
    def run_events(self,*events):
        return possessions([dict(e,id=i) for i,e in enumerate(events)])
    def test_and_one(self):
        self.assertEqual(len(self.run_events(dict(kind="start",side="home"),dict(kind="made",side="home",and_one=True),dict(kind="ft_made",side="home",last=True))),1)
    def test_offensive_rebound(self):
        self.assertEqual(len(self.run_events(dict(kind="start",side="home"),dict(kind="miss",side="home"),dict(kind="oreb",side="home"),dict(kind="made",side="home"))),1)
    def test_defensive_rebound(self):
        self.assertEqual(len(self.run_events(dict(kind="start",side="home"),dict(kind="miss",side="home"),dict(kind="dreb",side="away"))),1)
    def test_incomplete(self):
        with self.assertRaises(ValueError):self.run_events(dict(kind="start",side="home"))
    def test_last_ft_miss_offensive_rebound(self):
        self.assertEqual(len(self.run_events(dict(kind="start",side="home"),dict(kind="ft_miss",side="home",last=True),dict(kind="oreb",side="home"),dict(kind="made",side="home"))),1)
    def test_retained_ball(self):
        result=self.run_events(dict(kind="start",side="home"),dict(kind="ft_made",side="home",last=True,retains_ball=True),dict(kind="made",side="home"))
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]["points"],3)
    def test_turnover(self):
        self.assertEqual(len(self.run_events(dict(kind="start",side="away"),dict(kind="turnover",side="away"))),1)
    def test_empty_period(self):
        self.assertEqual(self.run_events(dict(kind="period_end")),[])
    def test_wrong_rebound_side(self):
        with self.assertRaises(ValueError):self.run_events(dict(kind="start",side="home"),dict(kind="miss",side="home"),dict(kind="dreb",side="home"))
    def test_lineup_attribution(self):
        from scripts.possession_lineups import attribute
        events=[dict(id=0,kind="start",side="home"),dict(id=1,kind="made",side="home")]
        h=tuple(range(5));a=tuple(range(5,10))
        result=attribute(events,{1:{"home":h,"away":a}})
        self.assertEqual(result["home"][(h,"off")],1)
        self.assertEqual(result["away"][(a,"def")],1)
        with self.assertRaises(ValueError):attribute(events,{})
    def test_aligned_ratings(self):
        from scripts.possession_lineups import attribute,aligned_points,ratings
        events=[dict(id=0,kind="start",side="home"),dict(id=1,kind="made",side="home",points=3)]
        h=tuple(range(5));a=tuple(range(5,10))
        snaps={1:{"home":h,"away":a}}
        r=ratings(attribute(events,snaps),aligned_points(events,snaps))
        self.assertEqual(r["home"][h]["off_rtg"],300)
        self.assertEqual(r["away"][a]["def_rtg"],300)
        self.assertIsNone(r["home"][h]["net_rtg"])
    def test_raw_adapter(self):
        from scripts.possession_adapter import audit
        rows=[dict(ActionCD1=1,HomeAway=1),dict(ActionCD1=13,HomeAway=2),dict(ActionCD1=83)]
        self.assertEqual(audit(rows,{"home":3,"away":0})["possessions"],{"home":1,"away":1})
        with self.assertRaises(ValueError):audit(rows,{"home":2,"away":0})
    def test_raw_and_one(self):
        from scripts.possession_adapter import audit
        rows=[dict(ActionCD1=3,HomeAway=1,Period=1,RestTime="08:28"),dict(ActionCD1=22,HomeAway=2,Period=1,RestTime="08:28",PlayText="フリースローオンファウル1"),dict(ActionCD1=7,HomeAway=1),dict(ActionCD1=83)]
        self.assertEqual(audit(rows,{"home":3,"away":0})["possessions"]["home"],1)
    def test_raw_team_rebounds(self):
        from scripts.possession_adapter import audit
        rows=[dict(ActionCD1=2,HomeAway=1),dict(ActionCD1=19,HomeAway=1),dict(ActionCD1=6,HomeAway=1),dict(ActionCD1=18,HomeAway=2),dict(ActionCD1=3,HomeAway=2),dict(ActionCD1=83)]
        result=audit(rows,{"home":0,"away":2})
        self.assertEqual(result["possessions"],{"home":1,"away":1})
    def test_raw_disruptive_foul(self):
        from scripts.possession_adapter import audit
        rows=[dict(ActionCD1=94,HomeAway=2,PlayText="フリースローオンファウル2"),dict(ActionCD1=7,HomeAway=1),dict(ActionCD1=8,HomeAway=1),dict(ActionCD1=3,HomeAway=1),dict(ActionCD1=83)]
        self.assertEqual(audit(rows,{"home":3,"away":0})["possessions"],{"home":1,"away":0})
    def test_raw_ft_wrong_team(self):
        from scripts.possession_adapter import normalize
        with self.assertRaisesRegex(ValueError,"FT shooter side"):
            normalize([dict(ActionCD1=22,HomeAway=2,PlayText="フリースローオンファウル2"),dict(ActionCD1=7,HomeAway=2)])
    def test_raw_and_one_with_assist(self):
        from scripts.possession_adapter import audit
        rows=[dict(ActionCD1=c,HomeAway=s,Period=1,RestTime="08:28",PlayText=t) for c,s,t in [(3,1,""),(12,1,""),(22,2,"フリースローオンファウル1"),(7,1,""),(83,0,"")]]
        self.assertEqual(audit(rows,{"home":3,"away":0})["possessions"]["home"],1)
    def test_raw_flagrant_and_one_retained(self):
        from scripts.possession_adapter import audit
        rows=[dict(ActionCD1=c,HomeAway=side,Period=1,RestTime=clock,PlayText=t) for c,side,clock,t in [(1,1,"01:44",""),(12,1,"01:44",""),(93,2,"01:44","フリースローオンファウル1"),(8,1,"01:44",""),(1,1,"01:30",""),(83,0,"00:00","")]]
        self.assertEqual(audit(rows,{"home":6,"away":0})["possessions"]["home"],1)
    def test_technical_before_pending_ordinary_ft(self):
        from scripts.possession_adapter import audit
        rows=[dict(ActionCD1=c,HomeAway=s,PlayText=t) for c,s,t in [(22,1,"フリースローオンファウル2"),(21,1,"フリースローオンファウル1"),(7,2,""),(8,2,""),(7,2,""),(83,0,"")]]
        self.assertEqual(audit(rows,{"home":0,"away":2})["possessions"],{"home":0,"away":1})

    def test_conservation_and_attribution_difference(self):
        from scripts.possession_lineups import reconcile,attribution_diagnostics
        h=list(range(5)); a=list(range(5,10)); old=[0,1,2,3,10]
        events=[dict(id=0,kind="start",side="home"),dict(id=1,kind="made",side="home",and_one=True),dict(id=2,kind="ft_made",side="home",last=True)]
        snaps={2:{"home":h,"away":a}}
        r=reconcile(events,snaps,{"home":3,"away":0})
        self.assertEqual(r["home"][tuple(h)]["off_rtg"],300)
        with self.assertRaisesRegex(ValueError,"Point conservation"):
            reconcile(events,snaps,{"home":2,"away":0})
        actual={"home":[{"players":old,"pts":2,"opp_pts":0},{"players":h,"pts":1,"opp_pts":0}],"away":[{"players":a,"pts":0,"opp_pts":3}]}
        d=attribution_diagnostics(events,snaps,actual)
        self.assertEqual(d["sides"]["home"]["affected_lineups"],2)
        self.assertEqual(d["sides"]["home"]["net_delta"],{"pts":0,"opp_pts":0})
        self.assertEqual(d["sides"]["away"]["affected_lineups"],0)
        self.assertFalse(d["publishable"])

    def test_substitution_diagnostics(self):
        from scripts.possession_lineups import substitution_diagnostics
        events=[dict(id=0,kind="start",side="home"),dict(id=1,kind="made",side="home",and_one=True),dict(id=2,kind="ft_made",side="home",last=True)]
        a=list(range(5,10)); h=list(range(5)); changed=[0,1,2,3,10]
        snaps={0:{"home":h,"away":a},1:{"home":h,"away":a},2:{"home":changed,"away":a}}
        self.assertEqual(substitution_diagnostics(events,snaps)["counts"],{"home":1,"away":0,"either":1,"total":1})
        with self.assertRaisesRegex(ValueError,"Missing event"):
            substitution_diagnostics(events,{2:snaps[2]})

    def test_raw_event_provenance(self):
        from scripts.possession_adapter import normalize
        rows=[dict(ActionCD1=3,HomeAway=1,No=100,Period=1,RestTime="09:00"),dict(ActionCD1=83,No=200,Period=1,RestTime="00:00")]
        events=normalize(rows)
        self.assertEqual([e["source_index"] for e in events],[0,0,1])
        self.assertEqual(events[1]["source_no"],100)
        self.assertEqual(events[1]["clock"],"09:00")

    def test_stable_possession_totals(self):
        from scripts.possession_lineups import stable_possession_totals
        h=list(range(5)); a=list(range(5,10)); changed=[0,1,2,3,10]
        events=[dict(id=0,kind="start",side="home"),dict(id=1,kind="made",side="home",and_one=True),dict(id=2,kind="ft_made",side="home",last=True),dict(id=3,kind="start",side="away"),dict(id=4,kind="made",side="away")]
        snaps={i:{"home":h if i<2 else changed,"away":a} for i in range(5)}
        totals,excluded=stable_possession_totals(events,snaps)
        self.assertEqual(excluded,1)
        self.assertEqual(totals["away"][(tuple(a),"off")],1)
        self.assertEqual(totals["home"][(tuple(changed),"def")],1)
        self.assertEqual(sum(totals["home"].values()),1)

    def test_official_rebound_technical_resumption(self):
        from scripts.possession_adapter import audit, normalize
        def row(c,s,clock,text=""):
            return dict(ActionCD1=c,HomeAway=s,Period=3,RestTime=clock,PlayText=text)
        tech="テクニカルファウル（カテゴリ1） フリースローオンファウル1"
        # 506653 Q3: DREB, player technical made, same team turnover.
        d=[row(6,1,"3:42"),row(9,2,"3:39"),row(91,1,"3:36",tech),
           row(7,2,"3:36"),row(13,2,"3:29"),row(83,0,"0:00")]
        self.assertEqual(audit(d,{"home":0,"away":1})["possessions"],{"home":1,"away":1})
        self.assertEqual(sum(bool(e.get("technical_ft")) for e in normalize(d)),1)
        # 506647 Q2: coach technical, then ordinary three-shot award.
        d=[row(6,2,"2:21"),row(9,1,"2:19"),row(20,2,"2:17",tech),
           row(7,1,"2:17"),row(22,2,"2:10","フリースローオンファウル3"),
           row(7,1,"2:10"),row(7,1,"2:10"),row(7,1,"2:10"),row(83,0,"0:00")]
        self.assertEqual(audit(d,{"home":4,"away":0})["possessions"],{"home":1,"away":1})
        # 506647 Q3: team OREB, zero-FT personal foul, bench tech, offensive foul.
        d=[row(2,2,"5:38"),row(19,2,"5:35"),row(22,1,"5:35","フリースローオンファウル0"),
           row(21,1,"5:35",tech),row(7,2,"5:35"),
           row(23,2,"5:34","フリースローオンファウル0"),row(13,2,"5:34"),row(83,0,"0:00")]
        self.assertEqual(audit(d,{"home":0,"away":1})["possessions"],{"home":0,"away":1})
        with self.assertRaises(ValueError):
            normalize(d[:5]+[row(3,1,"5:34"),row(83,0,"0:00")])
        with self.assertRaises(ValueError):
            normalize(d[:4]+[row(7,1,"5:35")]+d[5:])

    def test_period_start_technical_ft_506629(self):
        from scripts.possession_adapter import normalize, audit
        def row(c,s,p,clock,text=""):
            return dict(ActionCD1=c,HomeAway=s,Period=p,RestTime=clock,PlayText=text)
        tech="テクニカルファウル（カテゴリ1） フリースローオンファウル1"
        d=[row(83,0,3,"0:00"),row(91,1,4,"10:00",tech),
           row(87,1,4,"10:00"),row(86,1,4,"10:00"),row(7,2,4,"10:00"),
           row(82,0,4,"10:00"),row(84,0,4,"10:00"),row(2,2,4,"9:39"),
           row(9,1,4,"9:35"),row(83,0,4,"0:00")]
        self.assertEqual(audit(d,{"home":0,"away":1})["possessions"],{"home":0,"away":1})
        self.assertEqual(sum(bool(e.get("technical_ft")) for e in normalize(d)),1)
        for bad in (d[:5]+d[6:],d[:7]+[row(2,1,4,"9:39")]+d[8:],d[1:]):
            with self.assertRaises(ValueError):
                normalize(bad)

    def test_hiroshima_post_basket_technical_506620(self):
        from scripts.possession_adapter import audit, normalize
        def row(c,s,clock,text=""):
            return dict(ActionCD1=c,HomeAway=s,Period=3,RestTime=clock,PlayText=text)
        d=[row(1,2,"8:40"),row(12,2,"8:40"),row(85,0,"8:37"),
           row(91,2,"8:35","テクニカルファウル（カテゴリ1） フリースローオンファウル1"),
           row(7,1,"8:35"),row(84,0,"8:35"),row(5,1,"8:11"),
           row(19,1,"8:09"),row(17,1,"8:09"),row(83,0,"0:00")]
        self.assertEqual(audit(d,{"home":1,"away":3})["possessions"],{"home":1,"away":1})
        self.assertEqual(sum(bool(e.get("technical_ft")) for e in normalize(d)),1)
        with self.assertRaisesRegex(ValueError,"Unsupported technical FT"):
            normalize(d[:6]+[row(5,2,"8:11")]+d[7:])

    def test_hiroshima_offensive_flagrant_turnover_506587(self):
        from scripts.possession_adapter import audit, normalize
        def row(c,s,clock,text="",pid="8"):
            return dict(ActionCD1=c,HomeAway=s,Period=3,RestTime=clock,PlayText=text,PlayerID1=pid)
        d=[row(6,1,"7:42"),row(9,2,"7:40"),
           row(22,1,"7:32","フリースローオンファウル0"),
           row(93,2,"7:28","フレグラントファウル フリースローオンファウル2"),
           row(13,2,"7:28"),row(87,2,"7:28"),row(86,2,"7:28"),
           row(7,1,"7:28",pid="75"),row(7,1,"7:28",pid="75"),
           row(13,1,"7:17",pid="75"),row(83,0,"0:00")]
        self.assertEqual(audit(d,{"home":2,"away":0})["possessions"],{"home":2,"away":1})
        for bad in (dict(d[4],PlayerID1="other"),dict(d[4],RestTime="7:27")):
            with self.assertRaisesRegex(ValueError,"Interrupted FT"):
                normalize(d[:4]+[bad]+d[5:])

    def test_hiroshima_category2_technical_506587(self):
        from scripts.possession_adapter import audit,normalize
        def row(c,s,clock,text=""):
            return dict(ActionCD1=c,HomeAway=s,Period=4,RestTime=clock,PlayText=text)
        d=[row(1,1,"2:51"),row(12,1,"2:51"),row(85,0,"2:47"),
           row(92,1,"2:46","テクニカルファウル（カテゴリ2） フリースローオンファウル1"),
           row(7,2,"2:46"),row(84,0,"2:46"),row(2,2,"2:36"),row(10,2,"2:32"),
           row(3,2,"2:25"),row(83,0,"0:00")]
        self.assertEqual(audit(d,{"home":3,"away":3})["possessions"],{"home":1,"away":1})
        with self.assertRaises(ValueError):
            normalize(d[:3]+[dict(d[3],PlayText="不明 フリースローオンファウル1")]+d[4:])

    def test_hiroshima_nonpossession_missed_technical_506384(self):
        from scripts.possession_adapter import audit,normalize
        def row(c,s,clock,text=""):
            return dict(ActionCD1=c,HomeAway=s,Period=4,RestTime=clock,PlayText=text)
        d=[row(4,2,"0:24"),row(85,0,"0:22"),
           row(21,1,"0:22","ベンチテクニカルファウル（カテゴリ1） フリースローオンファウル1"),
           row(87,2,"0:22"),row(86,2,"0:22"),row(8,2,"0:22"),
           row(87,2,"0:22"),row(86,2,"0:22"),row(1,1,"0:11"),row(83,0,"0:00")]
        self.assertEqual(audit(d,{"home":3,"away":2})["possessions"],{"home":1,"away":1})
        self.assertEqual(sum(e["kind"]=="deadball_technical_miss" for e in normalize(d)),1)
        with self.assertRaises(ValueError):
            normalize(d[:5]+[dict(d[5],ActionCD1=7)]+d[6:])
        with self.assertRaises(ValueError):
            normalize(d[:5]+[dict(d[5],HomeAway=1)]+d[6:])
        with self.assertRaisesRegex(ValueError,"Invalid deadball technical miss"):
            self.run_events(dict(kind="start",side="home"),
                            dict(kind="deadball_technical_miss",side="away",technical_ft=True))

    def test_scoring_displacement_trace_preserves_actual_substitution(self):
        from scripts.possession_probe import ending_vs_raw_scoring, raw_scoring_events, scoring_displacement_row
        from scripts.possession_adapter import normalize

        rows = [dict(No=i, ActionCD1=c, HomeAway=s, PlayerID1=p, PlayText=t, Period=1, RestTime="8:38")
                for i, (c, s, p, t) in enumerate([
                    (4, 1, "1", ""), (22, 2, "10", "フリースローオンファウル1"),
                    (87, 2, "6", ""), (86, 2, "11", ""), (7, 1, "1", "")])]
        events = normalize(rows)
        raw = raw_scoring_events(rows)
        self.assertEqual(len(raw), 2)
        home, before, after = ["1","2","3","4","5"], ["6","7","8","9","10"], ["7","8","9","10","11"]
        snapshots = [{"home":home,"away":before},{"home":home,"away":after}]
        raw_snap = {e["id"]:snapshots[e["source_index"] == 4] for e in raw}
        snap = {e["id"]:snapshots[e["source_index"] == 4] for e in events}
        seen = []
        def record(*args):
            seen.append(scoring_displacement_row(*args, rows))
        official = {"home":3,"away":0}
        comparison = ending_vs_raw_scoring(events, snap, raw, raw_snap, official, on_displacement=record)
        self.assertEqual(comparison, ending_vs_raw_scoring(events, snap, raw, raw_snap, official))
        self.assertFalse(comparison["match"])
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0]["changed_sides"], ["away"])
        self.assertEqual(seen[0]["scoring_fives"]["away"], before)
        self.assertEqual(seen[0]["ending_fives"]["away"], after)
        self.assertEqual([r["ActionCD1"] for r in seen[0]["intervening_fouls_ft_and_substitutions"]],
                         [22,87,86,7])
        self.assertEqual(seen[0]["scoring_event"]["no"], 0)
        self.assertEqual(seen[0]["possession_end"]["no"], 4)
        seen.clear()
        stable = ending_vs_raw_scoring(
            events, {i:snapshots[0] for i in snap}, raw,
            {i:snapshots[0] for i in raw_snap}, official, on_displacement=record)
        self.assertTrue(stable["match"])
        self.assertEqual(seen, [])

    def test_offsetting_player_technicals_require_matching_opponents_and_clock(self):
        from scripts.possession_adapter import audit, normalize

        def event(code, side, text="", clock="3:58", player=None):
            return dict(ActionCD1=code, HomeAway=side, PlayText=text, RestTime=clock,
                        Period=2, PlayerID1=player)
        zero_tech = "テクニカルファウル フリースローオンファウル0"
        rows = [event(4, 1, clock="4:13"), event(22, 1, "フリースローオンファウル0"),
                event(91, 2, zero_tech, player="20"), event(91, 1, zero_tech, player="10"),
                event(84, 0), event(3, 2, clock="3:46"), event(83, 0, clock="0:00")]
        self.assertEqual(audit(rows, {"home": 2, "away": 2})["possessions"], {"home": 1, "away": 1})
        self.assertEqual(normalize(rows), normalize([dict(r, ActionCD1=85) if i in (2,3) else r
                                                    for i,r in enumerate(rows)]))
        for changed in (dict(HomeAway=2), dict(RestTime="3:57"), dict(PlayerID1=None),
                        dict(PlayText="テクニカルファウル フリースローオンファウル1")):
            with self.subTest(changed=changed):
                with self.assertRaisesRegex(ValueError, "Unsupported technical FT context"):
                    normalize(rows[:3] + [dict(rows[3], **changed)] + rows[4:])

    def test_technical_after_offensive_foul_and_turnover_506720(self):
        from scripts.possession_adapter import audit, normalize
        rows = [dict(ActionCD1=c, HomeAway=h, Period=2, RestTime=t, PlayText=label)
                for c,h,t,label in [
                    (4,1,"9:46",""),
                    (23,2,"9:29","オフェンスファウル フリースローオンファウル0"),
                    (13,2,"9:29","ターンオーバー"),
                    (91,2,"9:29","テクニカルファウル フリースローオンファウル1"),
                    (7,1,"9:29",""),
                    (4,1,"9:17",""),
                    (83,0,"0:00",""),
                ]]
        self.assertEqual(audit(rows, {"home":5,"away":0})["possessions"],
                         {"home":2,"away":1})
        self.assertEqual(sum(e.get("technical_ft", False) for e in normalize(rows)),1)
        for label,bad in {
            "different inbound team":(5,{"HomeAway":2}),
            "unpaired foul":(1,{"ActionCD1":22}),
            "different clock for turnover":(2,{"RestTime":"9:30"}),
        }.items():
            with self.subTest(label=label):
                i,change=bad
                modified=[dict(r, **change) if j==i else r for j,r in enumerate(rows)]
                with self.assertRaisesRegex(ValueError, "Unsupported technical FT context"):
                    normalize(modified)

    def test_technical_then_resumption_after_same_clock_zero_award_foul(self):
        from scripts.possession_adapter import audit, normalize

        def event(code, side, text="", clock="4:59"):
            return dict(ActionCD1=code, HomeAway=side, PlayText=text, RestTime=clock, Period=3)
        rows = [event(1, 2), event(22, 1, "フリースローオンファウル0"),
                event(20, 1, "コーチテクニカルファウル フリースローオンファウル1"),
                event(7, 2), event(84, 0), event(3, 2, clock="4:55"),
                event(83, 0, clock="0:00")]
        self.assertEqual(audit(rows, {"home": 0, "away": 6})["possessions"], {"home": 0, "away": 2})
        self.assertEqual(sum(e.get("technical_ft", False) for e in normalize(rows)), 1)
        for index, change in ((1,dict(RestTime="5:00")), (5,dict(HomeAway=1)), (3,dict(HomeAway=1))):
            with self.subTest(index=index, change=change):
                changed = rows[:index] + [dict(rows[index], **change)] + rows[index+1:]
                with self.assertRaisesRegex(ValueError, "Unsupported technical FT context"):
                    normalize(changed)
