"""Lua 5.1 tests for the Shortest Path Forever API v2 handoff."""
from pathlib import Path

import pytest
from lupa.lua51 import LuaRuntime

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def run():
    lua = LuaRuntime()
    lua.execute("""
        NS, secret = {}, {}
        live, combat, interface = true, false, 16001
        function issecretvalue(value) return rawequal(value, secret) end
        function GetBuildInfo() return "1.60.1", "71619", "", interface end
        function InCombatLockdown() return combat end
        ctx = {IsCurrent=function() return live end}
        request = {mapID=1454, x=.3173, y=.3782, targetName="Éclaireur 狼"}
        reads, calls, state, accepted = 0, {}, {busy=false}, true
        api = {
            version=2, minor=18,
            JourneyState=function(...)
                reads=reads+1
                assert(select("#",...)==0)
                if duringRead then duringRead() end
                return state, "loading"
            end,
            Navigate=function(...)
                calls[#calls+1]={n=select("#",...), ...}
                if duringSend then duringSend() end
                return accepted
            end,
        }
        ShortestPathForever = {API=api}
    """)
    lua.execute((ROOT / "Adapter.lua").read_text(encoding="utf-8"),
                "NextShortestPathForever", lua.globals().NS)
    lua.execute("""
        A=assert(NS.Adapter)
        function enable()
            assert(A.OnEnable(ctx)==true)
        end
        function rejected(reason, count)
            local before=reads
            local ok,why=A.Navigate(ctx,request)
            assert(ok==false and why==reason, tostring(why))
            assert(reads==before+count and #calls==0)
        end
    """)
    return lua.execute


def test_lazy_availability_checks_client_and_api_without_actions(run):
    run("""
        local host=ShortestPathForever
        ShortestPathForever=nil
        assert(A.IsAvailable({})==false)
        ShortestPathForever=host
        assert(A.IsAvailable({host="ShortestPathForever"})==true)
        for _,value in ipairs({120107,11509,16000,16002,secret}) do
            interface=value
            assert(A.IsAvailable({})==false)
        end
        interface=16001
        for _,value in ipairs({1,3,"2",secret}) do
            api.version=value
            assert(A.IsAvailable({})==false)
        end
        api.version,api.minor=2,nil
        for _,key in ipairs({"Navigate","JourneyState"}) do
            local fn=api[key]
            api[key]=nil
            assert(A.IsAvailable({})==false)
            api[key]=fn
        end
        enable()
        assert(A.IsAvailable(ctx)==true)
        A.OnDisable()
        assert(reads==0 and #calls==0)
    """)


@pytest.mark.parametrize("journey", [
    "{busy=false}",
    "{busy=true,owner='QuestTargets',pending=false,settling=false}",
    "{busy=false,owner='QuestTargets',failure='unreachable'}",
])
def test_explicit_click_reads_once_and_uses_plain_api_functions(run, journey):
    run(f"""
        state={journey}
        enable()
        assert(A.Navigate(ctx,request)==true)
        assert(reads==1 and #calls==1 and calls[1].n==6)
        local owner,map,x,y,name,kind=unpack(calls[1])
        assert(owner=="QuestTargets" and map==1454 and x==.3173 and y==.3782)
        assert(name=="Éclaireur 狼" and kind=="objective")
    """)


def test_check_reads_without_navigating_and_never_reserves_ownership(run):
    run("""
        enable()
        assert(A.Check(ctx)==true and reads==1 and #calls==0)
        state={busy=false,owner="Other"}
        rejected("busy",1)
        state={busy=false}
        request.x,request.y=0,1
        assert(A.Navigate(ctx,request)==true)
        assert(reads==3 and #calls==1 and calls[1][3]==0 and calls[1][4]==1)
    """)


@pytest.mark.parametrize("journey", [
    "{busy=true}",  # player guidance
    "{busy=true,owner='Guide'}",
    "{busy=false,owner='Guide'}",  # paused
    "{busy=true,owner='QuestTargets',blocked='corpse'}",
    "{busy=false,blocked='combat'}",
    "{busy=false,pending=true}",
    "{busy=true,owner='QuestTargets',settling=true}",
])
def test_busy_state_never_replaces_guidance(run, journey):
    run(f"""
        state={journey}
        enable()
        local ok,why=A.Check(ctx)
        assert(ok==false and why=="busy" and reads==1)
        rejected("busy",1)
    """)


@pytest.mark.parametrize("journey", [
    "nil", "false", "{}", "{busy=1}", "{busy=secret}", "secret",
    "{busy=false,owner=secret}", "{busy=false,pending=secret}",
    "{busy=false,blocked=secret}", "{busy=false,settling=secret}",
    "{busy=false,owner=42}", "{busy=false,pending='no'}",
    "setmetatable({busy=false},{__index=function() error('proxy') end})",
])
def test_unreadable_or_malformed_state_fails_closed(run, journey):
    run(f"""
        state={journey}
        enable()
        local ok,why=A.Check(ctx)
        assert(ok==false and why=="failed" and reads==1)
        rejected("failed",1)
    """)


@pytest.mark.parametrize("change", [
    "request=nil", "request=secret", "request.owner='Other'",
    "request.mapID=0", "request.mapID=3.5", "request.mapID=2147483648",
    "request.mapID=secret", "request.x=-.1", "request.x=0/0", "request.y=math.huge",
    "request.y=1.01", "request.x='0.5'", "request.y=nil", "request.x=secret",
    "request.targetName=secret", "request.targetName=''", "request.targetName=' Wolf '",
    "request.targetName=string.rep('x',181)", "request.targetName='|cffffffffWolf|r'",
    "request.targetName='Wolf\\nOther'", "request.targetName='A;B'",
    "request.targetName='[x]'", "request.targetName='/cast'",
    "request=setmetatable({},{__index=request})",
])
def test_bad_request_does_not_query_host(run, change):
    run(f"""
        enable()
        {change}
        rejected("failed",0)
    """)


def test_disabled_and_obsolete_contexts_cannot_replay(run):
    run("""
        rejected("failed",0)
        enable()
        live=false
        rejected("failed",0)
        live=true
        A.OnDisable()
        rejected("failed",0)
        local old=ctx
        ctx={IsCurrent=old.IsCurrent}
        enable()
        assert(A.Navigate(old,request)==false and A.Check(old)==false)
        assert(reads==0 and #calls==0)
    """)


def test_combat_rejected_before_journey_read_and_no_replay(run):
    run("""
        enable()
        combat=true
        local ok,why=A.Check(ctx)
        assert(ok==false and why=="busy" and reads==0)
        rejected("busy",0)
        combat=secret
        rejected("failed",0)
        combat=false
        assert(A.IsAvailable(ctx) and reads==0 and #calls==0)
    """)


@pytest.mark.parametrize("change", [
    "ShortestPathForever=nil", "api.version=3", "interface=120107",
    "api.Navigate=nil", "api.JourneyState=nil", "ShortestPathForever.API=secret",
    "ShortestPathForever=setmetatable({},{__index=function() error('proxy') end})",
    "GetBuildInfo=function() error('missing') end", "InCombatLockdown=nil",
])
def test_direct_navigation_rechecks_availability(run, change):
    run(f"""
        enable()
        {change}
        rejected("failed",0)
    """)


@pytest.mark.parametrize(("change", "reason"), [
    ("live=false", "failed"), ("A.OnDisable()", "failed"), ("combat=true", "busy"),
    ("ShortestPathForever.API={version=2,Navigate=api.Navigate,JourneyState=api.JourneyState}", "failed"),
    ("api.Navigate=function() return true end", "failed"), ("api.version=1", "failed"),
])
def test_journey_read_cannot_authorize_a_different_host_or_generation(run, change, reason):
    run(f"""
        enable()
        duringRead=function() {change} end
        rejected("{reason}",1)
    """)


@pytest.mark.parametrize("failure", [
    "accepted=false", "accepted=nil", "accepted=1", "accepted='true'", "accepted=secret",
    "duringSend=function() error('refused') end",
])
def test_only_literal_true_is_accepted_and_no_retry(run, failure):
    run(f"""
        enable()
        {failure}
        local ok,why=A.Navigate(ctx,request)
        assert(ok==false and why=="failed" and #calls==1 and reads==1)
    """)


def test_read_exception_isolated_and_fresh_call_can_recover(run):
    run("""
        enable()
        duringRead=function() error("unavailable") end
        rejected("failed",1)
        duringRead=nil
        assert(A.Navigate(ctx,request)==true and reads==2 and #calls==1)
    """)


@pytest.mark.parametrize("hook", ["duringRead", "duringSend"])
def test_nested_host_callback_cannot_resubmit_the_click(run, hook):
    run(f"""
        enable()
        {hook}=function()
            {hook}=nil
            nested,reason=A.Navigate(ctx,request)
        end
        assert(A.Navigate(ctx,request)==true)
        assert(nested==false and reason=="busy")
        assert(reads==1 and #calls==1)
    """)


def test_late_api_replacement_and_host_side_request_mutation(run):
    run("""
        enable()
        local replacement={version=2,Navigate=api.Navigate,JourneyState=api.JourneyState}
        ShortestPathForever.API=replacement
        duringRead=function() request.mapID=secret; request.targetName="/cast" end
        assert(A.Navigate(ctx,request)==true)
        assert(reads==1 and #calls==1)
        assert(calls[1][2]==1454 and calls[1][5]=="Éclaireur 狼")
        assert(A.Navigate(ctx,request)==false and reads==1 and #calls==1)
    """)


def test_context_and_combat_errors_cannot_trigger_navigation(run):
    run("""
        enable()
        local current=ctx.IsCurrent
        ctx.IsCurrent=function() error("unloaded") end
        rejected("failed",0)
        ctx.IsCurrent=function() return secret end
        rejected("failed",0)
        ctx.IsCurrent=current
        InCombatLockdown=function() error("missing") end
        rejected("failed",0)
    """)
