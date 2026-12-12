from storyforge.worker import Worker


def run(s, agent, payload, **kw):
    """Submit one job, drain the queue, return (job, proposal)."""
    j = s.submit(agent, payload, **kw)
    Worker(s, concurrency=4).run_until_idle(30)
    j = s.queue.get(j["id"])
    return j, (s.proposals.get(j["proposal_id"]) if j["proposal_id"] else None)


def approve(s, prop, who="Jithin"):
    return s.approve(prop["id"], [v["content_hash"] for v in prop["versions"]], who)


def run_ok(s, agent, payload, **kw):
    j, p = run(s, agent, payload, **kw)
    assert j["status"] == "succeeded", (j["status"], j["error"])
    assert p["status"] == "open", p["impact"]
    return approve(s, p)
