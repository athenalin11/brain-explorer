"""Which Neurosynth vocabulary entries count as meaningful research keywords.

The raw Neurosynth vocabulary was produced by tokenising abstracts, so besides real concepts
("pain", "working memory", "amygdala") it also contains numbers ("2014"), cryptic abbreviations
("acc", "3t"), imaging-method jargon ("magnetic resonance", "voxel"), everyday academic words
("suggest", "furthermore") and word-order fragments ("cortex dlpfc", "play role").

`is_noise(term)` returns True for entries that should be dropped. Edit the sets below to tune it;
then rebuild with `python prepare_data.py` (and `npm run export-data` in the frontend).
"""
import re

# -- 1. cryptic abbreviations (the spelled-out concept is usually in the vocabulary too) -----------
ABBREVIATIONS = set("""
acc dacc pcc mpfc dmpfc dlpfc vlpfc vmpfc ofc pfc ifg mfg stg mtg sts psts spl ipl ips ppc tpj mtl sma
ffa dmn hc hcs ba gm wm fa fc rsfc alff reho roi rois ica vbm dti ppi eeg meg pet erp tms mr mt rs rt sd
se si sn td hz mm mg ms min et al hoc hum iq ad pd asd mdd mci ii iii iv vi sii mapp
""".split())

# -- 2. imaging-method / statistics / publishing jargon (any entry containing one is dropped) -----
METHOD_TOKENS = set("""
magnetic resonance tesla voxel voxels voxelwise bold scan scanned scanner scanning scans positron
tomography emission electroencephalography magnetoencephalography transcranial spin labeling arterial
tensor fractional anisotropy diffusion oxygen oxygenation blood significance statement wiley periodicals
random randomized randomly multivariate parametric parametrically factorial design designed designs
dataset datasets algorithm software protocol statistics amplitude frequency fluctuations
""".split())

# -- 3. everyday academic language (any entry containing one is dropped) ---------------------------
GENERIC_TOKENS = set("""
abilities ability able absence absent abstract accompanied accordance according accordingly account
accounted accounts accurate accurately achieve achieved acquired act acts actions activate activates
activations active actively activities actual actually adapted add addition additional additionally
addressed adjacent administered adopted advance advanced advances advantage affected affecting affects
age aged ages agent agreement aim aimed aims allow allowed allowing allows alter altered alters
alternating alternative analyses analysed analyze analyzed analyzing anatomically apart apparent appear
appeared appears application applied apply applying appropriate approach approaches approximately argue
arise aspect aspects assess assessed assessing assessment assessments assigned assume assumed assumption
attempt attempted attended attending attributed attributes available average avoid away background band
bands baseline basic basis bases beginning behavioral behaviorally behaviors behaviour behavioural best
better beneficial benefit benefits block blocked blocks brief broad broader brains button calculated
called candidate carried case cases cause caused causes center centered certain challenge challenges
challenging change changed changing character characteristic characteristics characterization characterize
characterized characterizing characters clarify class classic classical classified clear clearly close
closed closely cluster clusters clustering collected collectively combination combinations combined
combining commonly comparable compare comparing comparisons compatible complete completed completely
complex complexity component components composed comprehensive comprised computed concentration
concerning conclude conclusion concomitant concurrent concurrently conducted confirm confirmed
consecutive consequence consequences consequently consider considerable considered considering consisted
consistency consistently consisting consists constant constitute constrained construct constructed contain
contained containing contains content contents continuous continuously contrary contrast contrasted
contrasting contrasts contribute contributed contributes contributing contribution contributions
controlled controlling controversial conventional conversely conveyed corresponded corresponding
correspond correspondence corrected correction correctly correlate correlated correlates correlating
correlation correlations cost costs course courses covaried created criteria critical critically cross
crucial crucially current currently daily date day days debate debated declines decreases decreasing
define defined degree degrees delivered demand demanding demands demonstrate demonstrated demonstrates
demonstrating depend depended depending depends depicting derived described describing despite detailed
details detect detected detecting determine determined determining develop developed developing did differ
differed difference differences differential differentially differently differing differs difficult
difficulties difficulty digit dimension dimensional dimensions direct directed directions directly discuss
discussed discussion display displayed displays distinction distinguish distinguished distributed
distribution divided diverse documented does domain domains dot double drive driven driving earlier easy
effectively effects effect elements elevated elicit elicited elicits elucidate elucidated elusive embedded
emerge emerged emergence emerging employed employing enable enabled enables encompassing end engage
engaged engages engaging engagement entire equal equally equivalent especially essential establish
established estimate estimated estimates estimation evaluate evaluated evaluating evaluation evaluations
event events everyday evidence evidenced evident exact examination examining example excessive exclusively
executed execution exert exhibit exhibited exhibiting exist existence existing exists expected experience
experienced experiences experiencing experiment experimental experimentally experiments explain explained
explanation explicitly exploration exploratory explore explored exploring exposed expressed extend
extended extending extends extension extensive extensively extent extra extract extracted fact factor
factors failed far fashion fast faster fewer fields final finally fine fixed follow followed following
form forms formed forward fully functionally functioning functions fundamental furthermore future gains
gap general generally generalized generate generated generating generation given global greater greatest
group groups guide guided having heard held help high higher highest highlight highlighted highlights
highly hub hubs human humans idea identical identification identified identify identifying illustrate
imagine imagined immediate immediately impact impacts implementation implemented implications implicate
implicated imply importance important importantly improve improved improvement improvements improves
include included includes inconsistent increases increasing increasingly independent independently index
indexed indicate indicated indicates indicating indices indirect individual individually individuals
induce induced induces inducing infer influence influenced influences information initial initially input
inputs instead instructed instruction instructions interestingly interplay interpret interpretation
interpreted introduced introduction investigate investigates investigating investigation investigations
involve involved involvement involves involving issue issues joint just key kinds know known lack lacking
large largely larger late later lead leading leads led length level levels light like likelihood likely
limitations limited line linear linearly link linked linking links list literature little local located
location locations long longer low lower machine main mainly maintain maintained maintaining majority make
manipulated manipulating manipulation manipulations manner map maps mapped mapping marked mass match
matched matching material materials maximal maximum mean means meaningful measure measured measurement
measurements measures measuring mechanism mechanisms mediate mediated mediates mediating median method
methods methodological methodology mid minimal mixed model models modeling moderate modified modulate
modulated modulates modulating modulation modulations months moving names native nature near necessary
need needed needs neuro new newly nineteen eighteen fourteen thirteen thirty seven seventeen sixteen
non noted notably notion number numbers numerous obtain obtained observations occur occurred occurrence
occurring occurs offer offers ones ongoing open operation operations opportunity opposed opposite optimal
optimized options original overall overcome overlap overlapped overlapping paper parameter parameters
partial partially participant participants participate participated particular particularly partly parts
people perform performed performing performance performances period periods persons phase phases
phenomena phenomenon pointing point points portion portions position possibility possible possibly post
potential potentially potentials powerful pre preceded preceding precise predict predicted predicting
predicts predominantly preliminary presence presentation presentations presented presenting press
presumably previous previously primarily principal prior priori probably problem problems procedure
procedures process processed processes produce produced producing profile profiles prominent promising
pronounced proper properties proportion propose proposed provide provided provides providing published
purpose pure quality quantified quantify quantitative question questions range ranging rapid rapidly rare
rarely ratio rationale real receive received receiving recently recorded recording recordings recruit
recruited recruitment recruits reduce reduces reducing reduction reductions reference referred refers
regard regarding regardless regional regular reliable reliably reliance relied relies rely relate
relates relation relations relationship relationships relatively relevance relevant remain remained
remaining remarkably remembered remembering repeat repeated repeatedly replicate replicated report
reported reports represented representing represents require required requirements requires requiring
research researchers residual resolution resolve resources respect respective respectively respond
responded responding responds responsible responsive responsiveness restricted result resulted resulting
reveal revealing reveals reversed rich rise robust role roles run runs sample samples sampling scale
scales score scores search second seeds selected separate separated separately separation series serve
served serves session sessions set sets setting settings severe shape shaped shapes share shared shed
shifted shifting showing shown shows sided signs similarly simple simply simulated simultaneous
simultaneously single site sites situation situations size sizes slower small smaller solving sought
sources special specified spectral stable stage stages standard standardized static status step
storage stored strategies strategy strong stronger strongest strongly striking structure structures
students studied studying subsequent subsequently subserve subserved subserving subset substantial
substantially subtle subtraction success successful successive suffering sufficient suggest suggested
suggesting suggests supported supporting supports surprisingly surrounding taken taking targeted targets
task tasks tend tendency term terms test tested testing tests theoretical theories thought thoughts time
times tissue tool tools total traditional traditionally trajectories transfer transformation transient
trend trial trials triggered true turn twice type types typical typically unaffected underlie underlies
underlying underpinning underpinnings understand understanding understood unexpected unique uniquely
unknown unlike unrelated upcoming upper use useful users uses using usually utility utilized valid
validated validity valuable values variable variables variance variation variations varied varies variety
various vary varying vector version versus vs viewed violations vivo watched watching way ways weak
weaker week weeks weight weighted whilst wide widely widespread window wise world year years yield
yielded stimuli stimulus stimulated healthy condition conditions controls
asked believed chosen choose carriers chinese english german clips learned listened met took seen place play
played playing plays pole great good free head sum sub inter intra multi anti fronto occipito parieto
temporo cortico visuo oral online undergoing outside order origin past partner paced zone half cohort
community family education history common correct incorrect poor poorer poorly worse lesser normal inform
inhibit enhance enhances enhancing facilitate facilitated facilitates regulate regulating recognize
recognized recognizing reflect reflected reflecting reflects represent integrate integrated integrating
interact interacting interacts encode encoded evoke evoked localize localized differentiate
differentiated dissociate dissociated discriminate discriminated compensate emphasize disentangle
hypothesize hypothesized hypotheses manifest suppressed attenuated diminished isolate isolated focus
focused focusing oriented organized connected coupled compromised deactivated automated intact preserved
heightened perceive perceived perceiving unclear uncertain sparse summary shift shifts short shorter
systems technique techniques target threshold track view rate rates rated central core canonical
biological physical personal electrical external internal deep dual putative peak axis crus tom echo sectional sighted temporale amplitudes blind stop parallel crossover
""".split())

# -- 4. only meaningless when they stand alone (fine inside "working memory", "major depression") -
EXACT = set("""
working work function functional state states signal signals response responses major matter multiple
primary secondary spatial spectrum early structural young younger old older control controls healthy
""".split())

# entries that are only fragments of a longer phrase, or lists of contrasting terms
EXACT_PHRASES = set(line.strip() for line in """
amygdala response
amygdala responses
motor response
motor responses
emotional responses
dynamic causal
causal modeling
default network
distributed network
control network
early stage
early stages
children adolescents
cognitive emotional
congruent incongruent
disorder adhd
disorder ocd
disorder ptsd
encoding retrieval
functional structural
structural functional
male female
men women
negative neutral
negative positive
positive negative
primary secondary
sensory motor
spatial temporal
state functional
state connectivity
state networks
undergoing functional
visual auditory
auditory visual
visual word
young older
verbal working
mind tom
temporal inferior
motor premotor
fronto striatal
cortical subcortical
functional connections
intrinsic functional
network connectivity
mode network
""".strip().split("\n"))

DIRECTION = set("anterior posterior superior inferior middle medial lateral ventral dorsal rostral caudal".split())
AREA = set("frontal temporal parietal occipital prefrontal premotor fronto parieto occipito temporo".split())
STRUCT = set("""amygdala hippocampus insula thalamus cerebellum precuneus striatum cingulate hypothalamus
caudate putamen""".split())
CONTAINER_FIRST = set("cortex cortices gyrus gyri lobe lobes sulcus lobule lobules operculum connectivity".split())


def is_noise(term: str) -> bool:
    toks = term.lower().split()
    if not toks:
        return True
    if any(re.search(r"\d", t) for t in toks):
        return True                                           # numbers, 3t, m1, "ba 44"
    if any(t in ABBREVIATIONS or t in METHOD_TOKENS or t in GENERIC_TOKENS for t in toks):
        return True
    if len(toks) == 1:
        return toks[0] in EXACT or (len(toks[0]) > 5 and toks[0].endswith("ly") and toks[0] != "family")
    if term.lower() in EXACT_PHRASES:
        return True
    a, b = toks[0], toks[-1]
    if a in CONTAINER_FIRST:                                  # "cortex dlpfc", "gyrus anterior"
        return True
    if a in DIRECTION and b in DIRECTION:                     # "anterior posterior"
        return True
    if a in STRUCT and (b in DIRECTION or b in STRUCT):       # "amygdala hippocampus"
        return True
    if a in AREA and b in AREA:                               # "frontal parietal"
        return True
    return False
