# Brave New World II: HelixCTW for Decentralized LLMs, RWAs, and Micropayments. The Future of DataCenters

### John M. Santi

*A sequel to "Brave New World: The World-Changing Potential of the Tokenization of RWAs as Dynamic NFTs."*

> Note: This article is a high-level, theoretical sketch. It is written for educational and entertainment purposes only and shall not be construed as financial or technical advice. Crypto and blockchain assets can be highly volatile. Never invest more than you are willing to be laughed at for losing, and always do your own research. -J. Santi

## A Quick Look Back

In the first Brave New World, I argued that the real promise of tokenizing Real World Assets is not synthetic securities. It is the immutable, expandable, privacy-preserving registration of titled assets as dynamic NFTs, what my friend Steffen Feike calls Tokenized Blockchain-based Title Registers. The engine underneath that vision was always the same simple instinct: do not make every node carry everything. Spread the weight across sets of nodes, RAID-array style, and let Decentralized Identifiers and Zero-Knowledge Proofs decide who sees what.

This sequel asks a different question. What happens when that same shared-node engine stops only storing the world and starts thinking about it?

## The Idea, Kept Simple

Picture idle hardware all over the world, pooled together, serving Ai inference that nobody can snoop on, and paid for in money nobody can read over your shoulder. That is the whole story in one breath:

> Anyone with spare compute earns private micropayments by serving language-model inference. Anyone who needs inference pays as they go, without revealing their prompts, their identity, or how much they spent.

I call the network HelixCTW. The name is less important than the principle, so let me state the principle plainly and only once, because everything else hangs on it:

**Midnight is the trust, identity, and settlement layer. It is not the storage layer, and it is not the compute layer.**

Midnight does what it does beautifully: private state, zero-knowledge verification of contract logic, and identity gated by Decentralized Identifiers. The heavy lifting, the actual running of a model and the actual holding of large files, lives off to the side on the shared nodes and on durable decentralized storage. Keep those jobs separate and the whole thing stays honest.

## Three Threads, One Loom

There are three ideas braided together here, and it helps to see them as separate strands before watching them weave.

- **Decentralized LLMs.** Models run across many independent machines instead of inside one company's walls.
- **Real World Assets.** The title registers from the first article, now something an Ai can reason over, not just a vault things sit in.
- **Micropayments.** Tiny, private, pay-as-you-go payments that make the first two economically real.

Midnight is the loom. It does not spin the thread and it does not wear the cloth. It just holds everything in the right place while the pattern forms.

## The Shape of the Ask: Intents, Not Instructions

There is a quiet shift happening in how we tell computers what to do, and it is worth naming on its own because everything above gets easier once you see it. For most of computing history we handed machines instructions: do this, then this, then that, step by step, and woe to you if you got the order wrong. An intent is the opposite posture. An intent is you stating the outcome you want and letting the system work out the path. "Get me private inference from a model at least this capable, for under this price, in the next few seconds." You say what. The network figures out how.

I want to be honest that this idea is in the air rather than mine alone, because a good idea with three independent inventors is worth more than a clever one with only you. Charles Hoskinson has called intent-based transactions the next frontier for crypto, arguing that the chains which win will be the ones that let people declare outcomes instead of hand-assembling every transaction. Google, coming at it from the far opposite end of the industry, is rebuilding Search around agents that infer your intent and then go and act on it for you. When the founder of a major blockchain and the largest search company on earth walk toward the same idea from opposite directions, it is worth standing still and paying attention.

I have been building in this direction for a while. My project AgenticDID is founded on intents: you tell a local agent what you want, it proves who you are with a zero-knowledge proof, and it routes the request to whatever specialized agent can actually do the job, without leaking your identity or your business to the platforms standing in the middle. There is a short [demo video](https://youtu.be/OQS3FvZOTsg) that shows the whole flow in a couple of minutes, and the [code is open](https://github.com/bytewizard42i/AgenticDID_io_me) for anyone who wants to see how the gears turn.

Now set that interaction model on top of HelixCTW and the whole thing clicks into place. A request for inference is simply an intent. The network is the resolver. Idle machines compete to satisfy the ask, the best fit wins the job, and settlement happens quietly underneath. And here is the part that only works with privacy, so it belongs to this story and not someone else's: on a transparent chain, a visible intent is an open invitation to be front-run, your ask copied and beaten to the finish line before it ever settles. Keep the intent private, the way Midnight does, and that entire class of predatory behavior simply has nothing to look at. Intents give you the comfort of saying what you want. Privacy is what makes saying it out loud safe.

## The One Hard Problem, Told Honestly

Whenever someone hears "decentralized Ai," the sharp question arrives within thirty seconds: if I pay a stranger's machine to run a model, how do I know it ran the right model and gave me an honest answer?

I want to answer this the honest way, because hand-waving is how good ideas earn bad reputations. Proving an enormous model's entire computation with a zero-knowledge proof is not practical today. The cost is far too high. So I will not pretend the chain magically proves the math.

Instead, trust is layered and pragmatic. Computation can run inside protected hardware that attests to exactly which model it loaded. A fraction of jobs can be quietly re-run on a second machine, and any disagreement becomes a dispute that costs the dishonest node its stake. Reputation accrues to identities over time. Real zero-knowledge proofs are saved for the smaller, higher-value cases where they are actually affordable. The chain's job in all of this is to be the court, not the laborer: it holds the stake, weighs the evidence, and pays or punishes, privately.

## Money That Minds Its Own Business

This is the part a transparent ledger simply cannot do, and it is worth getting the details right.

Charging per word of output means fractions of a cent. You cannot post a transaction for every fraction of a cent, so payments stream quietly between two parties and only the net result ever settles on chain. When it settles, it reveals neither the running tally, nor who spoke to whom, nor a single word of the conversation. On a transparent chain, your spending is a leaked business plan. Here it stays yours.

A word on how value and fees work on Midnight, because the distinction matters and is easy to get wrong. NIGHT is the token, the thing that holds value. DUST is not a token at all. It is a renewable resource that NIGHT generates over time and that is used only to pay transaction fees. Think of NIGHT as a solar panel and DUST as the electricity it produces. Splitting value from fees this way is part of what lets a public fee payment happen without leaking a private balance.

## Where the Files Live

The first article worried out loud about files quietly disappearing when nobody is paid to keep them. The honest answer is durable, decentralized storage where persistence is something operators continuously prove, rather than something we simply hope for. Networks like Filecoin make "please keep my file" into an enforceable promise.

So the division of labor is clean. The chain holds the small, sensitive truth: the commitments, the access rules, the pointer to where the real bytes live. Decentralized storage holds the large, encrypted bulk: the model weights, the asset documents, the media. The compute nodes fetch what they need, check it against the on-chain fingerprint, and only then go to work. Everything large is encrypted before it ever leaves your hands.

## What I Am Careful Not To Claim

Two temptations, named out loud so they do not quietly become lies.

First, I am not going to dress up "useful work" as the thing that secures the chain. Making useful computation resistant to fakery and Sybil attacks is an unsolved research problem, and I would rather lean on a proven consensus foundation and treat compute as a staked marketplace. Midnight already does something clever here. Its consensus, called Minotaur, is multi-resource: it blends proof of work and proof of stake so that security comes from more than one kind of resource at once, and no single resource can quietly take over. Useful work in HelixCTW earns payment in this design; it does not pretend to secure the ledger.

Second, "the world's greatest datacenter" is a fine thing to say at a party and a weak thing to build a thesis on. The thesis is humbler and stronger: a confidential compute marketplace. That version survives a hard question.

## The Future of DataCenters

Here is the picture I keep coming back to. Not a single hyperscale campus humming behind a fence, owned by one company that reads everything that passes through it. Instead, a fabric of ordinary machines, owned by ordinary people and ordinary businesses, renting their spare moments to a world that needs to think. The asset registries of the first article and the intelligence that reasons over them living in the same privacy-respecting home. A global oracle that can answer hard questions about the world's assets, and answer them without confessing.

That is the brave new world I keep chasing. Not an Ai that watches you, but an Ai you can use without being watched. Not a datacenter that owns its tenants, but a datacenter its tenants own. Less is more. More on this soon.

## A Note on Accuracy

This article was checked against the official Midnight documentation, the Midnight MCP reference, and the underlying research so that its few concrete claims are stated correctly: the NIGHT token and the DUST fee resource, and Midnight's multi-resource Minotaur consensus that combines proof of work and proof of stake. Where the design depends on technology that is still maturing, such as verifying large-model computation, I have tried to say so plainly rather than promise more than the field can deliver today.

The claims about intents are real and verifiable, not rhetorical flourish. Charles Hoskinson described intent-based transactions as a coming frontier for crypto in his October 2025 [Crypto Crow interview](https://www.youtube.com/watch?v=HybXioqRr9A). Google's reorientation of Search around agentic systems that infer and act on user intent was announced at its 2026 I/O keynote. And AgenticDID, my own intent-founded identity layer, is open source with a public [demo](https://youtu.be/OQS3FvZOTsg) and [repository](https://github.com/bytewizard42i/AgenticDID_io_me), so the claim that I build this way can be checked rather than taken on faith.

## Acknowledgments

Built on the shoulders of the Midnight team and my many generous connections, with special thanks to Steffen Feike Esq. for "Tokenized Blockchain-based Title Registers," and to everyone who has patiently answered my incessant questions these last several years. Long live Crypto.
