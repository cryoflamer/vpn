-module(vpn_gateway_SUITE).
-export([all/0, groups/0, suite/0, init_per_group/2, end_per_group/2,
         init_per_testcase/2, end_per_testcase/2,
         event_roundtrip/1, udp_roundtrip/1, peer_roundtrip/1,
         controlled_failure/1, tcp_distribution/1]).

suite() -> [{timetrap, {seconds, 30}}].
all() -> [{group, local}, {group, distributed}].
groups() -> [{local, [sequence], [event_roundtrip, udp_roundtrip]},
             {distributed, [], [peer_roundtrip]}].

init_per_group(Group, Config) -> [{probe_group, Group} | Config].
end_per_group(_, _) -> ok.
init_per_testcase(Case, Config) -> [{probe_case, Case} | Config].
end_per_testcase(_, _) -> ok.

event_roundtrip(Config) ->
    local = proplists:get_value(probe_group, Config),
    event_roundtrip = proplists:get_value(probe_case, Config),
    {ok, Pid} = vpn_event_bus:start_link(),
    try
        {ok, _} = vpn_event_bus:subscribe(self()),
        ok = vpn_event_bus:publish(#{type => gateway_ct_probe}),
        receive
            {vpn_event, #{type := gateway_ct_probe, sequence := 1}} -> ok
        after 2000 -> ct:fail(event_timeout)
        end,
        ok = vpn_event_bus:unsubscribe(self()),
        #{subscriber_count := 0} = vpn_event_bus:status()
    after gen_server:stop(Pid)
    end,
    undefined = whereis(vpn_event_bus),
    ok.

udp_roundtrip(_Config) ->
    {ok, A} = gen_udp:open(0, [binary, {active, false}, {ip, {127,0,0,1}}]),
    try
        {ok, B} = gen_udp:open(0, [binary, {active, false}, {ip, {127,0,0,1}}]),
        try
            {ok, {_, Port}} = inet:sockname(B),
            ok = gen_udp:send(A, {127,0,0,1}, Port, <<"gateway-ct">>),
            {ok, {{127,0,0,1}, _, <<"gateway-ct">>}} = gen_udp:recv(B, 0, 2000)
        after gen_udp:close(B)
        end
    after gen_udp:close(A)
    end,
    ok.

peer_roundtrip(_Config) ->
    %% Standard I/O control channel: no epmd, external network or extra caps.
    {ok, Peer, _Node} = peer:start_link(#{connection => standard_io,
        args => ["+S", "2:2", "+SDcpu", "1", "+SDio", "1", "+A", "2"],
        wait_boot => 10000}),
    try
        "27" = peer:call(Peer, erlang, system_info, [otp_release]),
        Remote = peer:call(Peer, erlang, self, []),
        true = is_pid(Remote),
        PeerId = peer:call(Peer, os, getpid, []),
        true = PeerId =/= os:getpid()
    after peer:stop(Peer)
    end,
    ok.

controlled_failure(_Config) -> ct:fail(gateway_expected_failure).

tcp_distribution(_Config) ->
    {ok, _} = net_kernel:start(['gateway_ct@127.0.0.1', longnames]),
    true = erlang:set_cookie(node(), gateway_ct_fixture),
    try
        {ok, Peer, Node} = peer:start_link(#{name => gateway_peer,
            host => "127.0.0.1", longnames => true,
            connection => standard_io,
            args => ["+S", "2:2", "+SDcpu", "1", "+SDio", "1", "+A", "2",
                     "-setcookie", "gateway_ct_fixture",
                     "-kernel", "inet_dist_use_interface", "{127,0,0,1}"],
            wait_boot => 10000}),
        try
            pong = net_adm:ping(Node),
            true = lists:member(Node, nodes()),
            {ok, Names} = net_adm:names("127.0.0.1"),
            true = lists:keymember("gateway_peer", 1, Names),
            Node = erpc:call(Node, erlang, node, [], 5000),
            Remote = erpc:call(Node, erlang, self, [], 5000),
            Node = node(Remote),
            Node = rpc:call(Node, erlang, node, [], 5000),
            pong = erpc:call(Node, net_adm, ping, [node()], 5000),
            true = lists:member(node(), erpc:call(Node, erlang, nodes, [], 5000)),
            true = erlang:monitor_node(Node, true),
            peer:stop(Peer),
            receive
                {nodedown, Node} -> ok
            after 5000 -> ct:fail(nodedown_timeout)
            end,
            false = lists:member(Node, nodes()),
            true = erlang:monitor_node(Node, false),
            ct:pal("TCP distribution: bidirectional RPC and nodedown verified")
        after catch peer:stop(Peer)
        end
    after net_kernel:stop()
    end,
    ok.
