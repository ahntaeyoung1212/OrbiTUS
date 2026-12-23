"""Stage SBd: the D3(BJ) dispersion correction written for OrbiTUS (engine/d3) and its integration
with PySCF (features/dispersion.py).

Independent checks: reference values of the `dftd3` library for 12 sample molecules (fixtures
below; the full comparison over all 137 samples is in the stage report), finite differences of our
own energy (gradient) and gradient (Hessian), translational / rotational invariance, and PySCF runs
with and without the correction (the difference must be exactly the D3 term, since D3 does not
change the density).
"""

import numpy as np
import pytest

from orbitus.engine import calc, options, symmetry
from orbitus.engine.d3 import d3bj, pyscf_backend
from orbitus import features
from orbitus.features import dispersion as feat  # noqa: F401  (registers the setting and hooks)

features.load_all()   # the solvent setting of stage SB, if present

from conftest import random_rotation

# Reference values from the `dftd3` library 1.7.0 (simple-dftd3, two-body D3(BJ), atm=False),
# computed for these geometries (Bohr, from src/orbitus/data/examples/*.xyz) by a script outside the
# repository (stage report SBd). Energies in Hartree, gradients in Hartree/Bohr.
LIBRARY_REFERENCE = {
    "H2O": {
        "Z": [8, 1, 1],
        "X": [[0.0, 0.0, 0.22166487441148175], [0.0, 1.4309006215206648, -0.886659497645927], [0.0, -1.4309006215206648, -0.886659497645927]],
        "e_b3lyp": -5.738756569867e-04,
        "g_b3lyp": [[0.000000000000e+00, -7.485122802162e-23, -2.335734694169e-06], [0.000000000000e+00, 1.264696440104e-06, 1.167867347084e-06], [0.000000000000e+00, -1.264696440104e-06, 1.167867347084e-06]],
        "e_pbe": -3.594686557095e-04,
        "g_pbe": [[0.000000000000e+00, -1.068666399210e-22, -1.436334078789e-06], [0.000000000000e+00, 9.654836808099e-07, 7.181670393945e-07], [0.000000000000e+00, -9.654836808099e-07, 7.181670393945e-07]],
    },
    "CH4": {
        "Z": [6, 1, 1, 1, 1],
        "X": [[0.0, 0.0, 0.0], [1.1881086090365456, 1.1881086090365456, 1.1881086090365456], [-1.1881086090365456, -1.1881086090365456, 1.1881086090365456], [-1.1881086090365456, 1.1881086090365456, -1.1881086090365456], [1.1881086090365456, -1.1881086090365456, -1.1881086090365456]],
        "e_b3lyp": -1.913534909500e-03,
        "g_b3lyp": [[2.405836075766e-22, 1.829328660506e-22, 1.029965813305e-21], [6.203956567033e-06, 6.203956567033e-06, 6.203956567033e-06], [-6.203956567033e-06, -6.203956567033e-06, 6.203956567033e-06], [-6.203956567033e-06, 6.203956567033e-06, -6.203956567033e-06], [6.203956567033e-06, -6.203956567033e-06, -6.203956567033e-06]],
        "e_pbe": -1.184715211536e-03,
        "g_pbe": [[-2.806338784878e-22, -1.428825951394e-22, -1.428825951394e-22], [4.209750600591e-06, 4.209750600591e-06, 4.209750600591e-06], [-4.209750600591e-06, -4.209750600591e-06, 4.209750600591e-06], [-4.209750600591e-06, 4.209750600591e-06, -4.209750600591e-06], [4.209750600591e-06, -4.209750600591e-06, -4.209750600591e-06]],
    },
    "NH3": {
        "Z": [7, 1, 1, 1],
        "X": [[0.0, 0.0, 0.21826336738726465], [1.771807214392202, 0.0, -0.5094701631827407], [-0.885903607196101, 1.5342686405343737, -0.5094701631827407], [-0.885903607196101, -1.5342686405343737, -0.5094701631827407]],
        "e_b3lyp": -1.219425158184e-03,
        "g_b3lyp": [[2.472378335613e-09, 5.156774780959e-23, -1.933063210309e-06], [5.522977838877e-06, 1.219322573128e-24, 6.450313892845e-07], [-2.762725108607e-06, 4.783181713623e-06, 6.440159105121e-07], [-2.762725108607e-06, -4.783181713623e-06, 6.440159105121e-07]],
        "e_pbe": -7.629948659052e-04,
        "g_pbe": [[1.542122205310e-09, 2.238582596571e-23, -1.167245855783e-06], [3.806275839706e-06, 7.632646349998e-25, 3.895042153388e-07], [-1.903908980955e-06, 3.296376448999e-06, 3.888708202223e-07], [-1.903908980955e-06, -3.296376448999e-06, 3.888708202223e-07]],
    },
    "HI": {
        "Z": [53, 1],
        "X": [[0.0, 0.0, 0.0], [0.0, 0.0, 3.0409472796500974]],
        "e_b3lyp": -8.856958112518e-04,
        "g_b3lyp": [[0.000000000000e+00, 0.000000000000e+00, -6.896168168143e-06], [0.000000000000e+00, 0.000000000000e+00, 6.896168168143e-06]],
        "e_pbe": -4.668157563253e-04,
        "g_pbe": [[0.000000000000e+00, 0.000000000000e+00, -4.046168542440e-06], [0.000000000000e+00, 0.000000000000e+00, 4.046168542440e-06]],
    },
    "AsH3": {
        "Z": [33, 1, 1, 1],
        "X": [[0.0, 0.0, 0.0], [2.663227801419926, 0.0, -1.0760138725741177], [-1.331613900709963, 2.3064229237651617, -1.0760138725741177], [-1.331613900709963, -2.3064229237651617, -1.0760138725741177]],
        "e_b3lyp": -2.556739219662e-03,
        "g_b3lyp": [[1.922128627253e-13, 3.786562682056e-22, -5.706187516923e-07], [4.929294912982e-05, 1.751374599046e-25, 1.902063023368e-07], [-2.464647466102e-05, 4.268894599032e-05, 1.902062246777e-07], [-2.464647466102e-05, -4.268894599032e-05, 1.902062246777e-07]],
        "e_pbe": -1.414199084850e-03,
        "g_pbe": [[1.081457594465e-13, 1.659881794186e-22, -1.063760167720e-07], [2.964691247000e-05, 4.081298135353e-26, 3.545870138648e-08], [-1.482345628907e-05, 2.567497923659e-05, 3.545865769276e-08], [-1.482345628907e-05, -2.567497923659e-05, 3.545865769276e-08]],
    },
    "BCl3": {
        "Z": [5, 17, 17, 17],
        "X": [[0.0, 0.0, 0.0], [3.307020717988858, 0.0, 0.0], [-1.653510358994429, 2.8639639590018495, 0.0], [-1.653510358994429, -2.8639639590018495, 0.0]],
        "e_b3lyp": -8.786727869040e-03,
        "g_b3lyp": [[2.228546978484e-14, -4.437242634732e-24, 0.000000000000e+00], [7.054520511979e-04, -2.186302242603e-23, 0.000000000000e+00], [-3.527260256101e-04, 6.109394005898e-04, 0.000000000000e+00], [-3.527260256101e-04, -6.109394005898e-04, 0.000000000000e+00]],
        "e_pbe": -4.478187285581e-03,
        "g_pbe": [[1.049298215710e-14, -7.936040807270e-23, 0.000000000000e+00], [3.090481990263e-04, -1.095191046786e-23, 0.000000000000e+00], [-1.545240995184e-04, 2.676435926745e-04, 0.000000000000e+00], [-1.545240995184e-04, -2.676435926745e-04, 0.000000000000e+00]],
    },
    "XeF4": {
        "Z": [54, 9, 9, 9, 9],
        "X": [[0.0, 0.0, 0.0], [3.66606868165622, 0.0, 0.0], [-3.66606868165622, 0.0, 0.0], [0.0, 3.66606868165622, 0.0], [0.0, -3.66606868165622, 0.0]],
        "e_b3lyp": -5.074184590185e-03,
        "g_b3lyp": [[4.450555277064e-24, 4.450555277064e-24, 0.000000000000e+00], [1.627335749673e-04, 1.369976979059e-23, 0.000000000000e+00], [-1.627335749673e-04, 1.369976979059e-23, 0.000000000000e+00], [1.369976979059e-23, 1.627335749673e-04, 0.000000000000e+00], [1.369976979059e-23, -1.627335749673e-04, 0.000000000000e+00]],
        "e_pbe": -2.718535390806e-03,
        "g_pbe": [[-2.307752073944e-23, -2.307752073944e-23, 0.000000000000e+00], [9.271068368112e-05, 1.192134101845e-23, 0.000000000000e+00], [-9.271068368112e-05, 1.192134101845e-23, 0.000000000000e+00], [1.192134101845e-23, 9.271068368112e-05, 0.000000000000e+00], [1.192134101845e-23, -9.271068368112e-05, 0.000000000000e+00]],
    },
    "TiCl4": {
        "Z": [22, 17, 17, 17, 17],
        "X": [[0.0, 0.0, 0.0], [2.3675435263394276, 2.3675435263394276, 2.3675435263394276], [2.3675435263394276, -2.3675435263394276, -2.3675435263394276], [-2.3675435263394276, 2.3675435263394276, -2.3675435263394276], [-2.3675435263394276, -2.3675435263394276, 2.3675435263394276]],
        "e_b3lyp": -1.712643655175e-02,
        "g_b3lyp": [[-9.437933214055e-22, -4.673372885749e-22, 4.116145545217e-24], [8.036142535470e-04, 8.036142535470e-04, 8.036142535470e-04], [8.036142535470e-04, -8.036142535470e-04, -8.036142535470e-04], [-8.036142535470e-04, 8.036142535470e-04, -8.036142535470e-04], [-8.036142535470e-04, -8.036142535470e-04, 8.036142535470e-04]],
        "e_pbe": -8.393987808404e-03,
        "g_pbe": [[-5.105963012226e-22, -2.591333950064e-22, -5.564401010525e-24], [3.625267563303e-04, 3.625267563303e-04, 3.625267563303e-04], [3.625267563303e-04, -3.625267563303e-04, -3.625267563303e-04], [-3.625267563303e-04, 3.625267563303e-04, -3.625267563303e-04], [-3.625267563303e-04, -3.625267563303e-04, 3.625267563303e-04]],
    },
    "MoF6": {
        "Z": [42, 9, 9, 9, 9, 9, 9],
        "X": [[0.0, 0.0, 0.0], [3.4393015467084127, 0.0, 0.0], [-3.4393015467084127, 0.0, 0.0], [0.0, 3.4393015467084127, 0.0], [0.0, -3.4393015467084127, 0.0], [0.0, 0.0, 3.4393015467084127], [0.0, 0.0, -3.4393015467084127]],
        "e_b3lyp": -9.493192062175e-03,
        "g_b3lyp": [[-3.085509967498e-23, -4.396866858488e-23, -4.396866858488e-23], [2.277890744569e-04, 3.063609479240e-23, 3.063609479240e-23], [-2.277890744569e-04, 3.063609479240e-23, 3.063609479240e-23], [3.063609479240e-23, 2.277890744569e-04, 7.713435440846e-24], [3.063609479240e-23, -2.277890744569e-04, 7.713435440846e-24], [3.063609479240e-23, 7.713435440846e-24, 2.277890744569e-04], [3.063609479240e-23, 7.713435440846e-24, -2.277890744569e-04]],
        "e_pbe": -5.079791160662e-03,
        "g_pbe": [[-3.732295171512e-23, 7.748466142337e-24, 7.748466142337e-24], [1.286882194188e-04, -1.248184544956e-23, -1.248184544956e-23], [-1.286882194188e-04, -6.751180611676e-24, -6.751180611676e-24], [-5.969073981507e-23, 1.286882194188e-04, -2.394317512534e-23], [-5.969073981507e-23, -1.286882194188e-04, -2.394317512534e-23], [-5.969073981507e-23, -2.394317512534e-23, 1.286882194188e-04], [-5.969073981507e-23, -2.394317512534e-23, -1.286882194188e-04]],
    },
    "S8": {
        "Z": [16, 16, 16, 16, 16, 16, 16, 16],
        "X": [[-3.0632793993183927, 3.126974830271287, 0.9602711409596617], [3.1269026094741488, 3.06318006265212, 0.9608230362302315], [-3.1270741590007094, -3.0632072025207764, 0.9601779886111048], [3.063107849791832, -3.127001970328915, 0.9607298838816746], [0.045195481979316825, 4.377133262169468, -0.9604346438434114], [-4.377033900558811, 0.045123282914029075, -0.9608907613689193], [4.377205450085371, -0.045096142856400685, -0.960110263472417], [-0.045023932452756196, -4.377106122111838, -0.9605663809979249]],
        "e_b3lyp": -4.333671517040e-02,
        "g_b3lyp": [[-1.355101170740e-03, 1.383296083895e-03, 2.538242119887e-04], [1.383276988120e-03, 1.355074910737e-03, 2.540683563272e-04], [-1.383322340371e-03, -1.355082085643e-03, 2.537830037734e-04], [1.355055818500e-03, -1.383303258906e-03, 2.540271481216e-04], [1.997805656477e-05, 1.936329360648e-03, -2.538965414812e-04], [-1.936303089472e-03, 1.995897042129e-05, -2.540983161931e-04], [1.936348441722e-03, -1.995179546924e-05, -2.537530439061e-04], [-1.993270432334e-05, -1.936322185683e-03, -2.539548186306e-04]],
        "e_pbe": -2.219115111452e-02,
        "g_pbe": [[-6.497359115570e-04, 6.632538257148e-04, 1.294559102711e-04], [6.632440869049e-04, 6.497225185898e-04, 1.295729710338e-04], [-6.632672169906e-04, -6.497261778639e-04, 1.294361520207e-04], [6.497127814763e-04, -6.632574850362e-04, 1.295532127876e-04], [9.579642882624e-06, 9.284188937569e-04, -1.294905903523e-04], [-9.284054954392e-04, 9.569908688835e-06, -1.295873359981e-04], [9.284286255242e-04, -9.566249393723e-06, -1.294217870560e-04], [-9.556512801146e-06, -9.284152344565e-04, -1.295185327068e-04]],
    },
    "glycine": {
        "Z": [1, 1, 1, 1, 1, 8, 8, 7, 6, 6],
        "X": [[1.4319185111593051, 2.7154150843000555, -1.6825995721773588], [1.4579967316783031, 2.691415562518079, 1.6986873825069064], [3.591152225539229, -1.2650436885521956, -1.5800148901846818], [3.6149556574332453, -1.2869497454661856, 1.506324281830243], [-4.57153070253005, 0.18700180101852523, 0.0365852827757672], [-3.067566221867036, 1.270429803526884, 0.03267583551063779], [-0.8665122477644279, -2.415042059876617, -0.010458372140361634], [3.6391430240391274, -0.12429881737659317, -0.0289491805086745], [1.4347520959567173, 1.5158178648801741, -0.00030665171638415877], [-0.9017145894669624, -0.10140118941764499, 0.006234765654900398]],
        "e_b3lyp": -1.064866556895e-02,
        "g_b3lyp": [[7.141994404663e-05, 1.665221406358e-04, -8.548469534756e-05], [7.274813663347e-05, 1.652998184759e-04, 8.672798567746e-05], [1.820728208745e-04, -7.620127251670e-05, -7.651854481456e-05], [1.832229919424e-04, -7.725976328317e-05, 7.261196829164e-05], [-1.921892423580e-04, -4.471327224971e-06, 1.450525728551e-06], [-3.221669380136e-04, 3.740564292469e-05, 2.750212605327e-06], [-2.146856012221e-04, -2.952741161969e-04, -4.400156452079e-07], [2.778903051117e-04, -1.422562860198e-05, -2.244202590569e-06], [1.254820238756e-04, 9.561617515929e-05, -2.891222855214e-07], [-1.837944408905e-04, 2.588330627996e-06, 1.435888380445e-06]],
        "e_pbe": -6.370867247940e-03,
        "g_pbe": [[4.145552797255e-05, 9.743341572418e-05, -5.034237560968e-05], [4.223771003155e-05, 9.671358151259e-05, 5.107489681486e-05], [1.066052669367e-04, -4.593042772508e-05, -4.473823712064e-05], [1.072775706041e-04, -4.654914197064e-05, 4.243226624150e-05], [-1.190524433725e-04, -3.363772819883e-06, 8.943183379674e-07], [-1.863884401224e-04, 2.313882764122e-05, 1.601756881254e-06], [-1.159082598884e-04, -1.626448875114e-04, -2.604683916854e-07], [1.543007992091e-04, -1.152817539137e-05, -1.271871043286e-06], [6.631693227687e-05, 5.230959215598e-05, -1.401899322582e-07], [-9.684466364771e-05, 4.209883844097e-07, 7.499038219674e-07]],
    },
    "caffeine": {
        "Z": [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 8, 8, 7, 7, 7, 7, 6, 6, 6, 6, 6, 6, 6, 6],
        "X": [[6.707479369773159, -3.036564121887186, 0.00019759278714632218], [-1.9123166467064383, -6.095273006735019, -1.6869047772258514], [-4.696828097489153, -5.268139897697618, 0.003994004194408742], [-1.9115607562566124, -6.093383280610454, 1.6945711500708704], [7.997972972308964, 1.4209209410071773, -0.0025819326150206315], [5.81968321150091, 3.3638367132350053, -1.7035558417807308], [5.820443410148354, 3.3657372098536174, 1.697193024882123], [-3.355312395847721, 5.927918286855768, -0.002562754729445483], [-5.480313332386539, 3.9206414238682155, 1.6742770578870263], [-5.4810622951003936, 3.9187690168946094, -1.6762077946589742], [0.9508060695305801, 4.801073462296331, -0.002895605230875387], [-5.84672634205281, -0.8915339379029357, 0.0018051998088489413], [-1.7677526276569384, -2.533517281043082, 0.001811008260038017], [4.254426068699988, 0.2135762927196162, -0.0010703849075723534], [-2.484148288273003, 1.9870843373468074, -0.0005551720556696719], [2.730740250109635, -3.7140295956492393, 0.001465146616295258], [1.6838319332589446, 0.4365647549303199, -0.0006203742210086026], [0.7990623405056742, -1.9928667038902952, 0.000935085430341419], [0.12065020220542343, 2.633937590352346, -0.0014989368091286057], [-3.539370863011615, -0.5247383943787766, 0.0010844342654180448], [4.792998050483772, -2.3205463498042502, 0.00022540917775469498], [-2.63513688689593, -5.14795329444343, 0.003465970684586562], [6.095774607700673, 2.2259441506412028, -0.0026066022336863784], [-4.277876835558268, 4.081655498816506, -0.0013247484690076343]],
        "e_b3lyp": -4.566162646163e-02,
        "g_b3lyp": [[1.592318608767e-04, -2.106475289328e-04, 8.212517695344e-08], [-1.128173657091e-04, -3.362951840265e-04, -1.232908963485e-04], [-1.677578878600e-04, -2.401986599699e-04, 1.717345543847e-07], [-1.127621498888e-04, -3.361571444373e-04, 1.237171197295e-04], [2.731302530174e-04, 1.193451969420e-04, -1.277508121663e-07], [3.044087611961e-04, 2.220226831772e-04, -1.351537123303e-04], [3.044690994303e-04, 2.221735287574e-04, 1.347693671033e-04], [-1.262486254601e-04, 2.698569821567e-04, -1.225871974813e-07], [-2.423234984637e-04, 2.108132532024e-04, 1.124901700528e-04], [-2.423738187000e-04, 2.106874526238e-04, -1.126173757123e-04], [6.065072970217e-05, 5.029749211924e-04, -2.946435835782e-07], [-6.597070403713e-04, -1.230551962009e-04, 2.162389768356e-07], [-1.170325178130e-04, -3.065089062018e-04, 1.974527152319e-07], [-3.027777910395e-04, -6.378276539465e-04, 4.241303226497e-07], [3.227971206042e-05, 2.338962325548e-04, -1.379278602291e-07], [3.534090024077e-04, 3.154750762817e-04, -2.553027253824e-07], [1.625479891579e-03, -1.907954918248e-03, 7.028965303072e-07], [3.135545779679e-03, 1.725055307171e-04, -7.973197276007e-07], [-1.658763325939e-04, 3.018904894341e-04, -1.316306701550e-07], [-1.392166975805e-04, -1.215561911440e-04, 9.905156796492e-08], [-3.756501201855e-03, 1.372141339401e-03, 7.290661821634e-08], [-1.663354589105e-04, -4.179682866627e-04, 2.707625546925e-07], [4.105077719350e-04, 9.286905016380e-05, -1.436638922177e-07], [-3.473824756379e-04, 3.915179331657e-04, -1.411450428063e-07]],
        "e_pbe": -2.723384398562e-02,
        "g_pbe": [[9.824986630582e-05, -1.248120868711e-04, 4.778816615056e-08], [-6.779814040947e-05, -2.040847606057e-04, -7.314558688789e-05], [-1.068944759109e-04, -1.484290689675e-04, 1.068441137865e-07], [-6.776538093514e-05, -2.040028618961e-04, 7.340394891953e-05], [1.709767042961e-04, 6.978543023447e-05, -7.721924391937e-08], [1.791236824055e-04, 1.338098267006e-04, -7.887265381671e-05], [1.791588932283e-04, 1.338978537546e-04, 7.864295631645e-05], [-7.788714692688e-05, 1.678222202575e-04, -7.637608186159e-08], [-1.479954384833e-04, 1.263552850822e-04, 6.641347674627e-05], [-1.480251472095e-04, 1.262810132754e-04, -6.648848964503e-05], [4.321640333420e-05, 2.875858757747e-04, -1.703769116475e-07], [-3.804205006824e-04, -6.792331299512e-05, 1.229973846880e-07], [-5.475932720763e-05, -1.716146469875e-04, 1.081470686640e-07], [-1.715106337387e-04, -3.599278108509e-04, 2.394836710437e-07], [1.118293062913e-05, 1.357583924068e-04, -7.836792353782e-08], [1.902489726218e-04, 1.757654395566e-04, -1.407539061956e-07], [9.430940839529e-04, -1.102092758999e-03, 4.050828084218e-07], [1.803678119646e-03, 1.014901461259e-04, -4.599091533946e-07], [-8.616147223481e-05, 1.494916385393e-04, -6.428245879326e-08], [-6.688165230968e-05, -6.594530050426e-05, 5.180393697967e-08], [-2.169672515971e-03, 8.126831466297e-04, 3.084041433815e-08], [-9.088328051809e-05, -2.312108968481e-04, 1.495273487106e-07], [2.113587710681e-04, 4.087109466595e-05, -7.008751993947e-08], [-1.936333149501e-04, 2.184461425212e-04, -7.879334610535e-08]],
    },
}


H2O = (["O", "H", "H"], [[0.0, 0.0, 0.1173], [0.0, 0.7572, -0.4692], [0.0, -0.7572, -0.4692]])
CH4_DIMER = (["C", "H", "H", "H", "H", "C", "H", "H", "H", "H"],
             [[0, 0, 0], [0.629, 0.629, 0.629], [-0.629, -0.629, 0.629], [-0.629, 0.629, -0.629],
              [0.629, -0.629, -0.629], [0, 0, 3.7], [0.629, 0.629, 3.071], [-0.629, -0.629, 3.071],
              [-0.629, 0.629, 4.329], [0.629, -0.629, 4.329]])


def st(**kw):
    s = dict(options.DEFAULT_SETTINGS)
    s.update(kw)
    return options.normalize_settings(s)


def _sym(symbols, coords):
    return symmetry.analyze(symbols, np.asarray(coords, float), 0.1, False)[2]


def _z(symbols):
    from pyscf.data import elements
    return np.array([elements.charge(s) for s in symbols])


# ------------------------------------------------------------------ engine

@pytest.mark.parametrize("name", list(LIBRARY_REFERENCE))
def test_library_reference(name):
    ref = LIBRARY_REFERENCE[name]
    for m in ("b3lyp", "pbe"):
        e, g = d3bj.dispersion(ref["Z"], ref["X"], d3bj.params_for(m), grad=True)
        assert abs(e - ref[f"e_{m}"]) < 1e-10
        assert np.abs(g - np.array(ref[f"g_{m}"])).max() < 1e-9


def test_gradient_finite_differences_and_invariance():
    ref = LIBRARY_REFERENCE["glycine"]
    Z, X = np.array(ref["Z"]), np.array(ref["X"])
    for m in ("hf", "wb97x"):           # a1 = 0 for wb97x: f = a2 only
        p = d3bj.params_for(m)
        e, g = d3bj.dispersion(Z, X, p, grad=True)
        h = 1e-4
        fd = np.zeros_like(X)
        for i in range(len(Z)):
            for k in range(3):
                Xp = X.copy(); Xp[i, k] += h
                Xm = X.copy(); Xm[i, k] -= h
                fd[i, k] = (d3bj.dispersion(Z, Xp, p) - d3bj.dispersion(Z, Xm, p)) / (2 * h)
        assert np.abs(g - fd).max() < 1e-10 * max(1.0, np.abs(g).max() * 1e4)
        assert np.abs(g - fd).max() < 2e-11
        # no net force or torque; energy invariant under rotation + translation
        assert np.abs(g.sum(0)).max() < 1e-14
        assert np.abs(np.cross(X, g).sum(0)).max() < 1e-13
        R = random_rotation(np.random.default_rng(5))
        e2, g2 = d3bj.dispersion(Z, X @ R.T + np.array([1.0, -2.0, 0.5]), p, grad=True)
        assert abs(e2 - e) < 1e-15 and np.abs(g2 - g @ R.T).max() < 1e-14


def test_cn_weights_and_c6_derivatives():
    ref = LIBRARY_REFERENCE["CH4"]
    Z, X = np.array(ref["Z"]), np.array(ref["X"])
    cn = d3bj.coordination_numbers(Z, X)
    assert 3.9 < cn[0] < 4.1 and np.all(np.abs(cn[1:] - 1.0) < 0.1)    # sp3 carbon, hydrogens
    for z, c in ((6, 2.4), (1, 0.4), (26, 5.0), (54, 0.7)):
        gw, dgw = d3bj.weights(np.array([z]), np.array([c]))
        assert abs(gw.sum() - 1.0) < 1e-14 and abs(dgw.sum()) < 1e-13
        hh = 1e-6
        gp, _ = d3bj.weights(np.array([z]), np.array([c + hh]))
        gm, _ = d3bj.weights(np.array([z]), np.array([c - hh]))
        assert np.abs((gp - gm) / (2 * hh) - dgw).max() < 1e-7
    # a huge CN: all weights underflow -> the reference with the largest CN takes the whole weight
    gw, dgw = d3bj.weights(np.array([6]), np.array([40.0]))
    assert gw[0].tolist() == [0, 0, 0, 0, 1, 0, 0] and not dgw.any()
    c6, dc6 = d3bj.c6_coefficients(Z, cn, with_derivative=True)
    assert np.allclose(c6, c6.T, rtol=0, atol=1e-13)
    hh = 1e-6
    for i in (0, 1):
        cp = cn.copy(); cp[i] += hh
        cm = cn.copy(); cm[i] -= hh
        fd = (d3bj.c6_coefficients(Z, cp) - d3bj.c6_coefficients(Z, cm)) / (2 * hh)
        off = np.arange(len(Z)) != i      # C6_ii depends on CN_i twice; the pair i-i never enters E
        assert np.abs(fd[i][off] - dc6[i][off]).max() < 1e-7


def test_hessian_vs_second_differences_of_energy():
    ref = LIBRARY_REFERENCE["NH3"]
    Z, X = np.array(ref["Z"]), np.array(ref["X"])
    p = d3bj.params_for("b3lyp")
    H = d3bj.hessian(Z, X, p)
    assert H.shape == (4, 4, 3, 3)
    M = H.transpose(0, 2, 1, 3).reshape(12, 12)
    assert np.abs(M - M.T).max() < 1e-15
    h = 5e-4
    x0 = X.reshape(-1)

    def E(x):
        return d3bj.dispersion(Z, x.reshape(-1, 3), p)
    for a, b in ((0, 0), (0, 5), (2, 11), (7, 7), (4, 9)):
        ea = np.eye(12)[a] * h
        eb = np.eye(12)[b] * h
        fd = (E(x0 + ea + eb) - E(x0 + ea - eb) - E(x0 - ea + eb) + E(x0 - ea - eb)) / (4 * h * h)
        assert abs(fd - M[a, b]) < 5e-10      # O(h^2) of the stencil; |H| ~ 3e-5


def test_parameters_and_refusals():
    assert set(d3bj.PARAMS) == {"hf", "pbe", "pbe0", "b3lyp", "blyp", "bp86", "wb97x"}
    assert d3bj.params_for("B3LYP") == {"s6": 1.0, "s8": 1.9889, "a1": 0.3981, "a2": 4.4211}
    assert d3bj.param_key("wb97x-v") == "wb97x" and d3bj.param_key("lda,vwn") is None
    with pytest.raises(d3bj.D3Error) as e:
        d3bj.params_for("m06")
    assert e.value.code == "no_d3_params" and "．" in e.value.message
    with pytest.raises(d3bj.D3Error) as e:
        d3bj.dispersion([1, 87], [[0, 0, 0], [0, 0, 3]], d3bj.params_for("pbe"))
    assert e.value.code == "d3_element"
    assert d3bj.dispersion([18], [[0, 0, 0]], d3bj.params_for("pbe")) == 0.0
    # beyond the pair cut-off (60 Bohr) nothing is left
    assert d3bj.dispersion([18, 18], [[0, 0, 0], [0, 0, 60.5]], d3bj.params_for("pbe")) == 0.0


# ----------------------------------------------------------------- settings

def test_setting_normalisation():
    assert options.DEFAULT_SETTINGS["dispersion"] == "none"
    assert "dispersion" in options.setting_keys("molecule")
    assert st()["dispersion"] == "none"
    assert st(dispersion="D3(BJ)")["dispersion"] == "d3bj"
    assert st(dispersion="d3bj", theory="dft", xc="pbe0")["dispersion"] == "d3bj"
    for kw, code in ((dict(theory="mp2"), "dispersion_correlated"), (dict(theory="ccsd_t"), "dispersion_correlated"),
                     (dict(theory="dft", xc="lda,vwn"), "dispersion_no_params"),
                     (dict(theory="dft", xc="m06-2x"), "dispersion_no_params")):
        with pytest.raises(options.SettingsError) as e:
            st(dispersion="d3bj", **kw)
        assert e.value.code == code and e.value.message.endswith("．")
    with pytest.raises(options.SettingsError) as e:
        st(dispersion="d4")
    assert e.value.code == "bad_settings"
    assert st(theory="mp2")["dispersion"] == "none"
    # ωB97X-D stays unavailable (PySCF refuses it; it is not a D3 functional)
    assert options.xc_available("wb97x-d") is False


# ------------------------------------------------------------------ PySCF

def test_pyscf_backend_energy_gradient_hessian():
    from pyscf import dft, gto, scf
    pyscf_backend.install()
    pyscf_backend.install()            # idempotent
    assert pyscf_backend.installed()
    mol = gto.M(atom=list(zip(*H2O)), basis="sto-3g", verbose=0)
    Z, X = _z(H2O[0]), mol.atom_coords()
    p = d3bj.params_for("hf")
    a = scf.RHF(mol); a.conv_tol = 1e-11; a.kernel()
    b = scf.RHF(mol); b.conv_tol = 1e-11; b.disp = "d3bj"; b.kernel()
    e_d3, g_d3 = d3bj.dispersion(Z, X, p, grad=True)
    assert abs((b.e_tot - a.e_tot) - e_d3) < 1e-9 and e_d3 < 0
    assert abs(b.scf_summary["dispersion"] - e_d3) < 1e-15
    gb, ga = b.nuc_grad_method().kernel(), a.nuc_grad_method().kernel()
    assert np.abs(gb - ga - g_d3).max() < 1e-12
    Hb, Ha = b.Hessian().kernel(), a.Hessian().kernel()
    assert np.abs(Hb - Ha - d3bj.hessian(Z, X, p)).max() < 1e-8
    # the xc suffix path of PySCF reaches the same backend
    c = dft.RKS(mol, xc="b3lyp-d3bj"); c.kernel()
    d = dft.RKS(mol, xc="b3lyp"); d.kernel()
    assert abs((c.e_tot - d.e_tot) - d3bj.dispersion(Z, X, d3bj.params_for("b3lyp"))) < 1e-8
    with pytest.raises(d3bj.D3Error):
        pyscf_backend.DFTD3Dispersion(mol, xc="b3lyp", version="d3zero")
    # ECP atoms: the true nuclear charge is used, not the reduced one
    m2 = gto.M(atom="I 0 0 0; H 0 0 1.6", basis="def2-svp", ecp="def2-svp", verbose=0)
    assert pyscf_backend.nuclear_charges(m2).tolist() == [53, 1] and m2.atom_charges()[0] < 53


def _pair(settings_none, settings_d3, symbols, coords):
    sym = _sym(symbols, coords)
    r0 = calc.single_point(symbols, coords, settings_none, sym)[0]
    r1 = calc.single_point(symbols, coords, settings_d3, sym)[0]
    return r0, r1


@pytest.mark.parametrize("kw,symbols,coords", [
    (dict(theory="hf"), *H2O),
    (dict(theory="dft", xc="b3lyp"), *H2O),
    # UKS. NH2 (2B1), not OH: the 2-Pi ground state of OH is degenerate, and on the DFT grid the SCF energy
    # depends on where the unpaired electron points (measured: 1.1e-6 Ha between 0 and 15 degrees), so two
    # runs can differ by 1e-6 Ha (seen on Windows) and the comparison at 1e-8 Ha below would test nothing.
    (dict(theory="dft", xc="pbe", spin=1), ["N", "H", "H"], [[0, 0, 0], [0, 0.8036, -0.6347], [0, -0.8036, -0.6347]]),
    (dict(theory="dft", xc="wb97x"), *H2O),
])
def test_single_point_carries_dispersion(kw, symbols, coords):
    r0, r1 = _pair(st(**kw), st(dispersion="d3bj", **kw), symbols, coords)
    assert "dispersion" not in r0
    d = r1["dispersion"]
    key = "hf" if kw["theory"] == "hf" else kw["xc"]
    X = np.asarray(coords, float) / 0.52917721092
    e = d3bj.dispersion(_z(symbols), X, d3bj.params_for(key))
    assert abs(d["e_disp_ha"] - e) < 1e-12 and d["e_disp_ha"] < 0
    assert abs(d["e_disp_ev"] - e * calc.HARTREE_TO_EV) < 1e-12
    assert abs(d["e_scf_ha"] + d["e_disp_ha"] - r1["e_tot_ha"]) < 1e-12
    assert d["model"] == "D3(BJ)" and d["parameters"]["s8"] == d3bj.PARAMS[key]["s8"]
    if kw.get("xc") == "wb97x" and kw["theory"] == "dft":
        # ωB97X-D3(BJ) is a different functional: the result names it, and the energy change is not e_disp
        assert d["functional_changed"] and d["functional_label"] == "ωB97X-D3(BJ)" == r1["theory_label"]
        assert "functional_note" in d and r0["theory_label"] == "ωB97X"
        assert abs((r1["e_tot_ha"] - r0["e_tot_ha"]) - e) > 10 * abs(e)
    else:
        assert "functional_changed" not in d and r1["theory_label"] == r0["theory_label"]
        assert abs((r1["e_tot_ha"] - r0["e_tot_ha"]) - e) < 1e-8
        assert r1["orbitals"] == r0["orbitals"] or np.allclose(
            [o["energy_ha"] for o in r1["orbitals"][r1["channels"][0]]],
            [o["energy_ha"] for o in r0["orbitals"][r0["channels"][0]]], atol=1e-7)


def test_total_gradient_vs_energy_differences():
    """The analytic gradient used by the optimisation (and TS/IRC) contains the D3 term."""
    from pyscf import gto
    s = st(theory="hf", dispersion="d3bj")
    symbols, coords = CH4_DIMER
    X = np.asarray(coords, float)

    def mf_at(Y):
        mol = calc.build_mol(symbols, Y, s)
        mf = calc.make_mf(mol, s)
        mf.conv_tol = 1e-12
        mf.kernel()
        return mf
    g = mf_at(X).nuc_grad_method().kernel()
    h = 1e-4   # Angstrom
    for (i, k) in ((5, 2), (1, 0)):
        Yp = X.copy(); Yp[i, k] += h
        Ym = X.copy(); Ym[i, k] -= h
        fd = (mf_at(Yp).e_tot - mf_at(Ym).e_tot) / (2 * h / 0.52917721092)
        assert abs(fd - g[i, k]) < 2e-6
    # and the D3 part alone is visible: the gradient differs from the one without it by g_d3
    s0 = st(theory="hf")
    mol = calc.build_mol(symbols, X, s0)
    mf0 = calc.make_mf(mol, s0); mf0.conv_tol = 1e-12; mf0.kernel()
    g_d3 = d3bj.dispersion(_z(symbols), mol.atom_coords(), d3bj.params_for("hf"), grad=True)[1]
    assert np.abs(g - mf0.nuc_grad_method().kernel() - g_d3).max() < 1e-7


def test_optimisation_includes_dispersion():
    symbols, coords = H2O
    sym = _sym(symbols, coords)
    s = st(theory="hf", dispersion="d3bj")
    out = calc.optimize(symbols, coords, s, sym, 0.1, False, max_steps=30)
    assert out["converged"]
    e_sp = calc.single_point(symbols, coords, s, sym)[0]["e_tot_ha"]
    assert abs(out["trajectory"][0]["energy_ha"] - e_sp) < 1e-7
    out0 = calc.optimize(symbols, coords, st(theory="hf"), sym, 0.1, False, max_steps=30)
    d = out["trajectory"][0]["energy_ha"] - out0["trajectory"][0]["energy_ha"]
    X = np.asarray(coords, float) / 0.52917721092
    assert abs(d - d3bj.dispersion(_z(symbols), X, d3bj.params_for("hf"))) < 1e-7


def test_vibration_hessian_includes_dispersion():
    from pyscf.hessian import thermo
    symbols, coords = H2O
    sym = _sym(symbols, coords)
    s0, s1 = st(theory="hf"), st(theory="hf", dispersion="d3bj")
    scf1, _, vib1 = calc.vibration(symbols, coords, s1, sym)
    assert "dispersion" in scf1
    # independent route: Hessian without D3 (PySCF) + our D3 Hessian, then the harmonic analysis
    mol = calc.build_mol(symbols, coords, s0)
    mf = calc.make_mf(mol, s0); mf.kernel()
    H = mf.Hessian().kernel() + d3bj.hessian(_z(symbols), mol.atom_coords(), d3bj.params_for("hf"))
    f = np.sort(np.real(thermo.harmonic_analysis(mol, H, imaginary_freq=False)["freq_wavenumber"]))
    f1 = np.sort([m["freq_cm"] for m in vib1["modes"]])
    assert np.abs(f - f1).max() < 0.05
    _, _, vib0 = calc.vibration(symbols, coords, s0, sym)
    f0 = np.sort([m["freq_cm"] for m in vib0["modes"]])
    assert np.abs(f1 - f0).max() > 0.05        # the term is really there


def test_scan_points_include_dispersion():
    symbols, coords = ["Ne", "Ne"], [[0, 0, 0], [0, 0, 3.1]]
    s0, s1 = st(theory="hf"), st(theory="hf", dispersion="d3bj")
    a = calc.scan(symbols, coords, s0, 2.8, 4.0, 3)
    b = calc.scan(symbols, coords, s1, 2.8, 4.0, 3)
    for p0, p1 in zip(a["points"], b["points"]):
        X = np.array([[0, 0, 0], [0, 0, p1["r"]]]) / 0.52917721092
        e = d3bj.dispersion([10, 10], X, d3bj.params_for("hf"))
        assert abs((p1["e_tot_ha"] - p0["e_tot_ha"]) - e) < 1e-9 and e < 0


@pytest.mark.skipif("solvent" not in options.setting_keys("molecule"), reason="solvent setting not registered")
def test_together_with_solvent():
    symbols, coords = H2O
    sym = _sym(symbols, coords)
    solv = "water"
    s0 = st(theory="hf", solvent=solv)
    s1 = st(theory="hf", solvent=solv, dispersion="d3bj")
    r0 = calc.single_point(symbols, coords, s0, sym)[0]
    r1 = calc.single_point(symbols, coords, s1, sym)[0]
    X = np.asarray(coords, float) / 0.52917721092
    e = d3bj.dispersion(_z(symbols), X, d3bj.params_for("hf"))
    assert abs((r1["e_tot_ha"] - r0["e_tot_ha"]) - e) < 1e-7
    assert abs(r1["dispersion"]["e_disp_ha"] - e) < 1e-12
    mol = calc.build_mol(symbols, coords, s1)
    mf1 = calc.make_mf(mol, s1); mf1.kernel()
    mf0 = calc.make_mf(calc.build_mol(symbols, coords, s0), s0); mf0.kernel()
    g_d3 = d3bj.dispersion(_z(symbols), mol.atom_coords(), d3bj.params_for("hf"), grad=True)[1]
    assert np.abs(mf1.nuc_grad_method().kernel() - mf0.nuc_grad_method().kernel() - g_d3).max() < 1e-6


# -------------------------------------------------------------------- HTTP

def test_http_worker_and_routes(server):
    st_, m = server.get("/api/meta")
    assert m["defaults"]["settings"]["dispersion"] == "none" and "dispersion" in m["setting_keys"]
    st_, info = server.get("/api/dispersion")
    assert st_ == 200 and info["model"] == "D3(BJ)" and info["hf"]["a2"] == 2.883
    avail = {f["id"]: f["available"] for f in info["functionals"]}
    assert avail["b3lyp"] and avail["wb97x"] and not avail["m06"] and not avail["lda,vwn"]
    server.post("/api/structure", {"example": "H2O"})
    r = server.run_job("scf", {"theory": "hf", "dispersion": "d3bj"})
    assert r["status"] == "done", r
    d = r["result"]["dispersion"]
    assert d["e_disp_ha"] < 0 and abs(d["e_scf_ha"] + d["e_disp_ha"] - r["result"]["e_tot_ha"]) < 1e-12
    r0 = server.run_job("scf", {"theory": "hf"})
    assert "dispersion" not in r0["result"]
    assert abs((r["result"]["e_tot_ha"] - r0["result"]["e_tot_ha"]) - d["e_disp_ha"]) < 1e-8
    st_, e = server.post("/api/jobs", {"kind": "scf", "settings": {"theory": "mp2", "dispersion": "d3bj"}})
    assert st_ == 400 and e["error"]["code"] == "dispersion_correlated"
    st_, est = server.post("/api/estimate", {"settings": {"theory": "dft", "xc": "m06", "dispersion": "d3bj"}})
    assert est["ok"] is False and "D3(BJ)" in est["message"]
