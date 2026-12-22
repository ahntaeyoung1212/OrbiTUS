# OrbiTUS

<img src="packaging/icon.png" width="128" alt="OrbiTUS icon">

English | [日本語](#日本語)

OrbiTUS is an educational application for using PySCF and CrystOD without the command line.
It is meant for the course "Computational Materials Science" of the Department of Materials Science and Technology, Faculty of Advanced Engineering, Tokyo University of Science,
where it takes the place of [pyscf-cli](https://github.com/ahntaeyoung1212/pyscf-cli) and the course scripts `calc_pyscf*.py`.

You load an XYZ file, look at the molecule in 3D, and run the following calculations with buttons only.
From 0.3.0 you can also load a CIF or POSCAR file and calculate the band structure and the density of states of a crystal.

The application has two languages, English and Japanese (see "Languages and editions").

## Features

In the left panel, ① to ⑤ are in the "Calculations" section, and ⑥ to ⑪ are in the collapsible "Advanced" section.

| Action | What it does |
|---|---|
| ① Calculate energy levels | Draws the energy-level diagram of the molecular orbitals. Click a level to show its wavefunction (isosurface). |
| ② Geometry optimization | Finds the structure with the lowest energy. Shows how the structure and the energy change on the way. |
| ③ Vibrational analysis | Calculates the vibrational frequencies and levels in the harmonic approximation. From 0.3.0 it also gives IR intensities, Raman activities (an extra calculation), thermochemistry and the group-theoretical selection rules. Click a level to see the molecule vibrate. |
| ④ MO diagram | Draws with CrystOD how the molecular orbitals form from the orbitals of the fragments. |
| ⑤ Scan | Changes one bond length, bond angle or dihedral angle and draws the curve of the total energy (up to 0.2.3: only the bond length of a diatomic molecule). You can choose "Rigid" or "Relaxed". |
| ⑥ Excited states (Advanced) | Calculates excitation energies and oscillator strengths with CIS / TDHF / TDA / TDDFT and draws the UV-vis spectrum. Shows the irreducible representation of each state and the selection rules. |
| ⑦ Transition-state search (Advanced) | Looks for a saddle point starting from the working structure, and checks with a vibrational analysis that there is exactly one imaginary frequency. |
| ⑧ Reaction path (IRC) (Advanced) | Follows the path from the transition state down to the valleys on both sides, and gives the barriers and the reaction energy. |
| ⑨ CASSCF (choose the active space) (Advanced) | You choose the active space on the energy-level diagram and run CASSCF / CASCI. Shows the occupation numbers of the natural orbitals and the main configurations. |
| ⑩ Walsh / correlation diagram (Advanced) | Connects the orbital energies by lines while the structure changes continuously, colored by irreducible representation. |
| ⑪ Ligand field and interaction diagram (Advanced) | Draws the splitting Δ of the d orbitals of a complex, and an interaction diagram that shows how the molecular orbitals form from the orbitals of two fragments. |
| Solvent (Advanced settings) | Includes the effect of a solvent with the continuum dielectric model IEF-PCM (16 solvents). |
| Dispersion correction (Advanced settings) | Includes Grimme's D3(BJ) correction. |
| Crystals: ① Crystal SCF, ② Band structure, ③ Density of states (DOS) | When you load a CIF / POSCAR file or a sample crystal, the left panel changes to the one for crystals. Bands are labeled with irreducible representations, and the projected density of states and COOP / COHP are drawn. |

After ①, the density of states (DOS) and the bond analysis (COOP / COHP) also appear in the "DOS" tab.
Molecular orbitals and normal modes are labeled automatically with the irreducible representations of the point group (1a₁, 1t₂, σg, πu and so on) and with their IR / Raman activity.
For how to use the new features see "New features (0.3.0)", for the conventions behind the numbers see "Notation and definitions", and for how the results were checked see "Summary of the verification".

## Download and installation

The files for distribution are on the [Releases](https://github.com/ahntaeyoung1212/orbitus/releases) page.

| OS | File (English edition) | File (standard edition, starts in Japanese) | Requirements |
|---|---|---|---|
| macOS | `OrbiTUS-0.3.0-en-macOS-arm64.dmg` | `OrbiTUS-0.3.0-macOS-arm64.dmg` | Mac with Apple silicon (M1 or later), macOS 12.3 (Monterey) or later |
| Windows | `OrbiTUS-0.3.0-en-Windows-x64-Setup.exe` | `OrbiTUS-0.3.0-Windows-x64-Setup.exe` | Windows 10 (version 1809 or later) or Windows 11, 64-bit (x64) |

You do not need to install Python or PySCF separately. At first, results are saved in the folder `OrbiTUS` in your home folder (you can change the folder in "Settings" in the app; see "Where results are saved").

### Languages and editions

There are two editions of the same app. The English edition (`-en-` in the file name) starts in English, and the standard edition starts in Japanese. Both contain both languages, so you can switch the language at any time in either one. Apart from this, only the read-me file in the `.dmg` and the language of the Windows installer differ.

- To switch the language, open "Settings" and use "言語 / Language" to switch between 日本語 (Japanese) and English. The page reloads. The structure and the results stay. The choice is saved and is used from the next start on, whichever edition is installed.
- Text that a calculation wrote into a result stays in the language of that calculation until you run the calculation again.
- The files of the English edition are `OrbiTUS-0.3.0-en-macOS-arm64.dmg`, `OrbiTUS-0.3.0-en-Windows-x64-Setup.exe` and `OrbiTUS-0.3.0-en-Windows-x64.zip`.
- The two editions cannot be installed side by side: installing one replaces the other. The settings stay, because both editions use the same settings folder.
- So far, the English mode and the English edition have been run on macOS only (macOS 15.6), not yet on Windows.

<!-- EN-CHECK: English mode / English edition: update "on macOS only" once it has run on Windows -->

### macOS

1. Open the `.dmg` file and drag OrbiTUS into the Applications folder.
2. The first time you start the app, one extra step is needed. The app is not notarized by Apple, so a plain double-click only shows a warning and the app does not open.
   - macOS 15 (Sequoia) or later: close the warning, open System Settings → Privacy & Security, and click "Open Anyway" in the Security section.
   - macOS 12 to 14: hold down the control key, click the app, and choose "Open" from the menu.

The same instructions are in the file `Read me first.txt` (standard edition: `はじめにお読みください.txt`, in Japanese) in the disk image. The app does not run on Intel Macs.

### Windows

1. Double-click `OrbiTUS-0.3.0-en-Windows-x64-Setup.exe` (standard edition: `OrbiTUS-0.3.0-Windows-x64-Setup.exe`). Administrator rights are not needed (the app is installed in your own user folder).
2. The installer has no code signature, so the Windows protection screen (SmartScreen) appears. Click "More info", check the file name, and then click "Run anyway".
3. Start OrbiTUS from the Start menu.

- The window uses the Microsoft Edge WebView2 Runtime. Windows 11 already has it. If a message on Windows 10 says that it was not found, follow the message and install it from the Microsoft page.
- On a PC where you cannot run the installer, you can use `OrbiTUS-0.3.0-en-Windows-x64.zip` (standard edition: `OrbiTUS-0.3.0-Windows-x64.zip`). Right-click the zip file, open Properties, check "Unblock", then extract it and run `OrbiTUS.exe` inside.
- To uninstall, use Settings → Apps in Windows. The setting for the results folder (`%LOCALAPPDATA%\OrbiTUS\settings.json`) is deleted, but the folder with your results stays. When you install a new version over an old one, the settings also stay.

### If you used QuantumChem-TUS

Up to 0.2.0 this app was called QuantumChem-TUS. From 0.2.1 it is called OrbiTUS.

- macOS: the old `QuantumChem-TUS.app` in the Applications folder is not removed automatically, so move it to the Trash yourself. The folder for results is now `~/OrbiTUS`. Your existing `~/QuantumChem-TUS` folder stays as it is; the app never moves or deletes it.
- Windows: the OrbiTUS installer automatically removes an installed QuantumChem-TUS before it installs OrbiTUS. The folder with your results (`%USERPROFILE%\QuantumChem-TUS`) stays as it is. New results are saved in `%USERPROFILE%\OrbiTUS`.

### Checking the downloaded file

The Releases page lists the SHA-256 of each file. You can get the value of your own file with the following commands.

```bash
shasum -a 256 OrbiTUS-0.3.0-en-macOS-arm64.dmg
```

```powershell
Get-FileHash OrbiTUS-0.3.0-en-Windows-x64-Setup.exe
```

## Running from source

```bash
.venv/bin/python -m orbitus --lang en
```

| Option | Meaning |
|---|---|
| (none) | Opens the app window. |
| `--lang en` / `--lang ja` | Sets the language for this run (English / Japanese). |
| `--browser` | Opens the app in the default browser instead of a window. |
| `--no-window --port 8941` | Runs only the server without opening a window (for development and tests). |
| `--workspace FOLDER` | Sets the results folder for this run only (it can then not be changed in "Settings"). |
| `--settings FILE` | Changes the location of the settings file (for development and tests). |
| `--self-test FOLDER` | Runs the self-test (see below). |

The language is taken from the first of these that is given: the option `--lang`, the environment variable `ORBITUS_LANG` (`ORBITUS_LANG=en` or `ORBITUS_LANG=ja`), the choice made in "Settings", the default of the edition, and otherwise Japanese. The source tree has no edition, so without any of these it starts in Japanese.

## How to use

1. Choose an XYZ file (or an SDF / MOL file from PubChem) with "Open file". You can also drop the file on the window. "Samples" contains 157 entries (145 molecules and 12 atoms), and 12 crystals in the group "Crystals" (see below). When you open a CIF or POSCAR file, the app changes to the crystal view (see the section "Crystals").
2. In "Calculation settings" on the left, choose the theory (mean field: HF / DFT; electron correlation: MP2 / CCSD / CCSD(T)), the basis set, the charge and the spin 2S. As in the course scripts, the spin is given as 2S = Nα − Nβ (the number of unpaired electrons). The solvent and the dispersion correction are in "Advanced settings".
3. Click one of the buttons ① to ⑤ in "Calculations". ⑥ to ⑪ appear when you open the collapsed "Advanced" section below them. During a calculation, its progress and a "Cancel" button are shown.
4. See the results in the tabs on the right: "Energy levels", "DOS", "Vibrations", "Scan", "Structure" and "Log". The results of ⑥ to ⑪ are in a second row of tabs ("Excited states", "Reaction path", "CASSCF", "Orbital correlation", "Ligand field"), which appear only when there is a result. Click a level to show the wavefunction or the vibration in the 3D view in the center.
5. "Results folder" at the top right opens the folder with the saved files, and "Settings" changes where results are saved.

In the "DOS" tab you can choose the decomposition (by orbital type, by element, element × orbital type), the projection method (Löwdin / Mulliken), the width σ of the Gaussian functions, and the energy zero (absolute / HOMO = 0). If you choose a pair of elements (such as C–H) in "Bond analysis", the COOP and −COHP curves appear.
In the "Scan" tab, click a point of the curve to show that structure in 3D. For a bond-length scan of a diatomic molecule, a fit around the lowest point gives the equilibrium bond length, the force constant and an estimate of the harmonic frequency. Up to 8 curves can be overlaid.

The units follow the course. Energies are given in eV first, with Hartree beside them (1 Hartree = 27.211386245988 eV). Lengths are in Å and frequencies in cm⁻¹. Barriers and thermochemical quantities are also shown in kJ/mol.

### Point group and symmetrization

When a molecule is loaded, the app determines its point group and, if "Symmetrize the structure" in "Advanced settings" is on, moves the atoms so that they have this symmetry exactly. "Tolerance (Å)" below it is the tolerance used to determine the point group (0.1 Å at first). Click "Apply to structure" to use a new value; the structure is then loaded again and the results are cleared.

- The field shows the tolerance that was really used for the structure on the screen. For example, it shows 0.01 for the result of "⑦ Transition-state search", which is analyzed with 0.01 Å on purpose. The value you set yourself is kept and is used again for the next structure.
- In slightly distorted molecules, the symmetry operations found with the chosen tolerance may not form a point group. The app then halves the tolerance, down to 0.001 Å at the lowest, until they do. If no point group is found even then, the molecule is treated as having no symmetry (C₁). A note in the "Structure" tab and in the "Log" tab gives the tolerance used. The structure is symmetrized only to the point group determined in this way.

### Sample molecules

"Samples ▾" in the header opens a list in 14 groups: diatomic molecules, triatomic molecules, hydrides, halides and hypervalent molecules, oxides, oxoacids and elemental molecules, hydrocarbons, aromatics and heterocycles, organic molecules with functional groups, biomolecules, transition-metal complexes, intermolecular interactions (dimers), reactions and transition states, distorted structures (for correlation diagrams), and atoms. At the bottom is the group "Crystals" (see the section "Crystals"). Type a Japanese name, a chemical formula or an English name in the field at the top to filter the list (for example "C6H6" or "benzene"; upper and lower case, full-width and half-width characters, and hiragana and katakana are not distinguished). Enter loads the first match and Esc closes the list. The start screen shows 12 basic molecules and the button "Show all sample molecules (157)". For the triplets O₂, B₂ and S₂, the spin 2S = 2 is set automatically. For ions the charge is set automatically, and for [Fe(H₂O)₆]²⁺ also the spin 2S = 4 (high spin).

Where the structures come from: many molecules are 3D conformers from PubChem, symmetrized to their point group (some were then also optimized with HF/def2-SVP); the PubChem CID is on line 2 of each file. Some inorganic molecules (PF₅, SF₄ and others) are idealized structures. The newly added diatomic molecules use experimental equilibrium bond lengths, and BeH₂, XeF₂, BH₃ and B₂H₆ were built from given bond lengths and bond angles (the values are on line 2 of each file). The 31 molecules of versions up to 0.2.2 have not been changed. The STO-3G basis set in PySCF 2.15 has no data for Xe, so use a basis set such as def2-SVP for XeF₂ and XeF₄.

The 20 structures added in 0.3.0 were all built by hand and have not been optimized (the values are on line 2 of each file).

- Transition-metal complexes (7): [TiF₆]²⁻, Cr(CO)₆, Ni(CO)₄, [PtCl₄]²⁻, [Ni(CN)₄]²⁻, [Co(NH₃)₆]³⁺, [Fe(H₂O)₆]²⁺. These are examples for ⑪ Ligand field. Calculate [PtCl₄]²⁻ with a def2 basis set.
- Intermolecular interactions (dimers, 4): Ar₂, methane dimer, water dimer, benzene dimer (T-shaped). For weakly bound dimers, do not use geometry optimization to find the minimum: change the distance between the molecules with ⑤ Scan (see "Limitations").
- Reactions and transition states (4): HCN ⇄ HNC, planar ammonia, eclipsed ethane, and an initial structure for the transition state of the SN2 reaction Cl⁻ + CH₃Cl. These are examples for ⑦ Transition-state search.
- Distorted structures (4): square-planar methane, linear water, SF₆ stretched along one axis, ethylene twisted by 90°. These are partners for ⑩ correlation diagrams (the atoms are in the same order as in the original sample).
- The methyl radical CH₃ (2S = 1) was added to the hydrocarbons.

## New features (0.3.0)

This part describes, in this order, the additions to ③ Vibrational analysis, ⑥ Excited states, the solvent and the dispersion correction in "Advanced settings", ⑤ Scan with ⑦ and ⑧, then ⑨, ⑩ and ⑪. The features for crystals are collected in the section "Crystals". Each section explains what you can learn (and how to use the feature), what the numbers mean, and what is not possible or needs care.

### Vibrational spectra (IR, Raman) and thermochemistry

You can view the results of "③ Vibrational analysis" with the switch **Levels | IR | Raman | Thermochemistry** at the top of the "Vibrations" tab. "Levels" is the same diagram of vibrational levels as before.

#### IR spectrum

If a vibration changes the dipole moment of the molecule, infrared light of that frequency is absorbed. ③ Vibrational analysis also gives the IR intensity (km/mol) of each vibration, without an extra calculation.

1. Run "③ Vibrational analysis" (preferably after a geometry optimization).
2. Choose "IR" in the "Vibrations" tab.
3. The height of each stick is the IR intensity. The curve is the sum of the sticks after each has been given a width (Lorentzian function). The horizontal axis is the wavenumber, with large values on the left (the same direction as in experimental spectra).
4. The "Line width" slider changes the width of the curve (full width at half maximum, 4–60 cm⁻¹).
5. If you enter a "Scale factor", the frequencies are shown multiplied by that factor (the value is shared by IR and Raman, and the CSV uses the same values as the screen). HF frequencies are about 10 % higher than experiment because HF neglects electron correlation and because of anharmonicity, so a factor of about 0.9 for HF, or about 0.96 for B3LYP, makes the comparison with experiment easier (these are rough values).
6. Click a stick to see that vibration move in 3D. Clicking a row of the table below does the same.
7. "Save figure" saves a PNG, and "Save CSV" saves the values of the sticks and the curve.

Degenerate vibrations (E or T, and Π of linear molecules) are combined into one stick, and their intensities are added. In the table, ν̃ is the wavenumber (cm⁻¹), IR is the IR intensity (km/mol) and Raman is the Raman activity (Å⁴/amu). The `mode` column of the CSV counts from 1 (ν1 is 1).

If a DFT calculation gives a frequency below 100 cm⁻¹, a note is shown, because low frequencies are sensitive to the grid used for the numerical integration of the exchange-correlation energy. For example, the stretching vibration of Ar₂ (B3LYP-D3(BJ)/def2-SVP) is 49 cm⁻¹ with the grid of OrbiTUS and 64 cm⁻¹ with a sufficiently fine grid (with the same grid, the value obtained from energy differences is also 64 cm⁻¹). Vibrations above 100 cm⁻¹ changed by no more than 0.4 cm⁻¹ in our tests when the grid was changed (the torsion of H₂O₂ at 321 cm⁻¹ by about 0.1 cm⁻¹).

#### Raman spectrum

If a vibration changes the polarizability (how easily the electron cloud is deformed), Raman scattering occurs. The Raman activity needs an extra calculation.

1. After "③ Vibrational analysis", choose "Raman" and click "Calculate Raman activity" (the estimated time is shown next to the button).
2. The app applies weak electric fields to the molecule, calculates the SCF and the energy gradient 19 times, and obtains the Raman activity (Å⁴/amu) from how much the polarizability changes with each vibration. The settings are the same as in ③, so if you change the settings, start again from ③.
3. ρ in the table is the depolarization ratio. It is smaller than 0.75 for totally symmetric vibrations and exactly 0.75 for all others.
4. The mean polarizability (Å³) is also shown.

When the solvent is set to anything other than "None (gas phase)", the Raman activity cannot be calculated yet.

#### Selection rules from group theory

Below the IR and Raman views, the app shows the point group, Γ_vib, and the activity of each irreducible representation that appears.

- IR active: one of x, y, z belongs to that irreducible representation (the table shows the component, as in "active (z)").
- Raman active: a quadratic function such as x² or xy belongs to that irreducible representation.
- In a molecule with an inversion center (CO₂, benzene and others), IR-active vibrations are Raman inactive and Raman-active vibrations are IR inactive (rule of mutual exclusion).
- If the structure has the symmetry of the point group exactly ("Symmetrize the structure" in "Advanced settings" is on), the calculated intensity of a vibration forbidden by group theory is also 0. Check this with the numbers in the table (IR or R crossed out in the "Group theory" column).
- A structure loaded with symmetrization off may be close to the point group without being exactly symmetric. Vibrations that should be forbidden then get a small intensity. The app marks these vibrations with *, and shows the largest such value and that the small intensity comes from the deviation of the structure. There may also be vibrations whose irreducible representation cannot be determined (– in the "Group theory" column).

The directions of the axes are the standard orientation of OrbiTUS (the coordinates in the "Structure" tab). Names may be interchanged with respect to a textbook, as with B₁ and B₂ of benzene.

#### Thermochemistry

Thermodynamic quantities at a temperature T and a pressure P are calculated in the ideal-gas, rigid-rotor and harmonic-oscillator approximations.

1. After "③ Vibrational analysis", choose "Thermochemistry".
2. When you enter a temperature (K) and a pressure (atm), the tables and the graph are updated immediately (initial values 298.15 K and 1 atm). The temperature can be 1–5000 K and the pressure 0.000001–10000 atm. If you enter a value outside the range, a message appears below the field, and the tables and the graph keep the previous values. The T and P that the values belong to are shown above the table.
3. How to read the tables:
   - Electronic energy E_el: the energy with the nuclei at rest (the SCF energy).
   - Zero-point energy ZPE: the vibrational energy that remains even at 0 K. E₀ = E_el + ZPE is the energy at 0 K.
   - Thermal correction (translation, rotation, vibration): the increase of the internal energy U because the molecule moves at temperature T.
   - Enthalpy H = U + RT, Gibbs energy G = H − TS.
   - The upper table gives total energies (eV and Hartree), the lower table gives differences from E_el (kJ/mol).
   - Entropy S (translation, rotation, vibration, electronic). The rotational entropy contains the rotational symmetry number σ (determined from the point group shown on the screen; for example, H₂O is C₂v, so σ = 2).
   - The electronic entropy is R ln(2S+1) (S is the spin quantum number). Orbital degeneracy (for example OH in ²Π) is not included.
4. The graph shows H(T) − H(0), −T·S(T) and G(T) − E₀ for 50–1000 K (kJ/mol). The vertical line is the chosen temperature.
5. "Save CSV" saves the numbers of the tables and the graph.

Notes:

- If there are imaginary frequencies (the structure is not an energy minimum), these vibrations are left out of the calculation and a warning is shown. Run a geometry optimization first.
- If there is a vibration below 50 cm⁻¹, the harmonic-oscillator approximation may give too large an entropy for it.
- For a single atom, only the translational and electronic contributions are shown, after "① Calculate energy levels".
- σ is determined from the point group shown on the screen. Even for a structure loaded with symmetrization off, σ = 12 is used if the point group is found to be D₆h.
- Energy changes of reactions, such as ΔG, are obtained as differences between the G values of molecules calculated with the same method and basis set.

### Excited states and absorption spectrum (UV-vis)

**What you can learn**

When a molecule absorbs ultraviolet or visible light, it goes to an "excited state", in which an electron has moved from an occupied orbital to a virtual orbital. The "Excited states" calculation runs the ground-state SCF and then finds, for a given number of states from the lowest up, the energy E (eV), the wavelength λ = 1239.84 / E (nm), and the oscillator strength f, which measures how strong the absorption is.

- **CIS / TDHF** (with HF) and **TDA / TDDFT** (with DFT) are available. TDA (Tamm–Dancoff approximation) uses only the components in which an electron "goes up"; with HF it is the same as CIS. Without TDA, the components that "go back" are also included, which gives TDHF / TDDFT (linear response).
- **Absorption spectrum**: the vertical lines have heights proportional to the oscillator strength f, and the curve is the molar absorption coefficient ε (L mol⁻¹ cm⁻¹), the sum of the states each broadened by a Gaussian function. The broadening is such that the integral of ε over the wavenumber gives f = 4.32 × 10⁻⁹ ∫ε dν̃. The width σ (eV) can be changed with a slider. The width of a real spectrum comes from molecular vibrations and the solvent; it is not a quantity determined by the calculation.
- **State symbols**: for example, 1 ¹B₁ is "the lowest singlet with ¹B₁ symmetry". For the totally symmetric irreducible representation of the ground state (A₁ and so on), the ground state counts as number 1, so the excited states are counted from 2. Degenerate states (E, Π and so on) are shown together as one set.
- **Selection rules**: when the ground state is totally symmetric, only excited states with the same irreducible representation as x, y or z can absorb light (allowed). All others are "forbidden (symmetry)", and the calculation also gives f = 0. Transitions from a singlet ground state to a triplet are "forbidden (spin)".
- **Main configurations**: the orbital-to-orbital electron transfers that make up the excited state, with their weights (%). For example, "HOMO (1b₁) → LUMO (4a₁) 87 %".
- **Natural transition orbitals (NTO)**: the "hole" is the orbital that the electron leaves, and the "electron" is the orbital that it enters. Even for a state in which many configurations are mixed, this one pair often describes it almost completely; the closer the weight (%) is to 100 %, the better the description. The "difference density" is the electron density of the excited state minus that of the ground state.

**How to use**

1. Load a molecule and choose the theory (HF or DFT) and the basis set.
2. Open "Advanced" on the left and click "⑥ Excited states".
3. In the dialog, choose the number of states (1–30, usually 10), singlets or triplets, and whether to use TDA. The bottom of the dialog shows the method that will actually be used (for example TDDFT (B3LYP)) and the estimated time.
4. Click "Calculate". When the calculation finishes, the "Excited states" tab opens.
5. Click a vertical line of the spectrum or a row of the table to show the transition diagram of that state (from which orbital to which; the thickness of the arrow is the weight) and the buttons "Hole", "Electron" and "Difference density". The buttons show the isosurface in the 3D view.
6. "Save CSV" saves the table of states and the spectrum, and "Save figure" saves the figure of the spectrum, in the results folder.

**What the numbers mean**

- E is an energy difference (vertical excitation energy): the value when only the electrons change and the structure stays that of the ground state. It corresponds to the position of the maximum in the absorption spectrum.
- f is a number between 0 and about 1; the larger it is, the stronger the absorption. States with f above 0.1 give strong absorption bands.
- In real molecules, even symmetry-forbidden states can appear weakly because of vibrations (this is not calculated).
- In benzene, the states ¹B₂u and ¹B₁u with f = 0 lie below the strongest absorption, ¹E₁u. With the coordinate axes of this app (the CrystOD convention), the names B₁u and B₂u can be interchanged with respect to a textbook.

**Limits and notes**

- Restricted open-shell calculations (ROHF / ROKS) are not possible. Calculate open-shell molecules with "Automatic" or "Unrestricted". With the unrestricted method you cannot choose singlets or triplets, and states with mixed spin can appear. When the symmetry of the ground state of an open-shell molecule cannot be determined reliably, the state symbols and the selection rules are not shown.
- Even if MP2, CCSD or CCSD(T) is selected, excited states are calculated with CIS / TDHF based on HF.
- The N excited states shown are always the lowest N (small calculations diagonalize the full matrix; large ones solve for more roots than needed and check them). If this cannot be confirmed, a note is shown.
- For atoms, no irreducible representation (point-group symbol) is given to the states.
- When the ground-state SCF solution is unstable (for example triplet O<sub>2</sub> with UHF/STO-3G), calculations without TDA (TDHF / TDDFT) cannot find the excited states, and the app shows a message that says so and asks you to check "Use TDA (Tamm–Dancoff approximation)" and calculate again. With TDA the calculation works.
- A larger number of states takes longer. For 10 states of benzene (B3LYP/def2-SVP), TDA takes some tens of seconds and TDDFT about twice as long.

### Solvent (IEF-PCM)

**What you can learn**

A molecule in solution is stabilized by the charge displacement (polarization) of the solvent molecules around it. When you set a "Solvent", the app uses **IEF-PCM** (a polarizable continuum model), which treats the outside of a cavity around the molecule as a continuous dielectric with dielectric constant ε. The electron distribution of the molecule polarizes the solvent, and the electric field of that polarization changes the electron distribution of the molecule in turn; this balance is solved within the SCF.

- You can choose from 16 solvents (water, methanol, ethanol, acetonitrile, DMSO, DMF, acetone, dichloromethane, THF, chloroform, diethyl ether, toluene, benzene, carbon tetrachloride, cyclohexane, hexane). ε and the refractive index n are the values of the solvent table in PySCF (Minnesota Solvent Descriptor Database).
- The "Method" line of the calculation shows, for example, "in water". The log shows the solvation energy (electrostatic part) in eV and kJ/mol.

**How to use**

1. Open "Advanced settings" and choose a solvent in "Solvent". The ε of the chosen solvent is shown beside it.
2. Run the energy levels, geometry optimization, vibrational analysis, excited states and so on as usual. The solvent is included in all of them.
3. To go back to the gas phase (no solvent), choose "None (gas phase)".

**What the numbers mean**

- The total energy is that in the solvent and is lower than in the gas phase. The main part of the difference is the electrostatic solvation energy E<sub>solv</sub>. It is some tens of kJ/mol for H₂O in water and several hundred kJ/mol for ions.
- Non-electrostatic contributions, such as cavity formation and dispersion, are not included. The value cannot be compared directly with experimental solvation free energies.
- For excited states, absorption is instantaneous, so the "nonequilibrium" treatment is used, in which only the electrons of the solvent keep up (n² is used as the dielectric constant instead of ε).

**Limits and notes**

- The MO diagram (CrystOD) is calculated in the gas phase, without the solvent.
- With a solvent, calculations take a little longer.
- MP2 / CCSD in a solvent uses the solvent polarization of the HF calculation unchanged.

### Dispersion correction D3(BJ)

**What you can learn**

Dispersion (the London force) is a weak attraction caused by the constant fluctuation of the electron distribution. It makes up a considerable part of the attraction between molecules: between rare-gas atoms, between methane molecules, in the stacking of benzene. HF contains no electron correlation, so it cannot describe this force at all. Common functionals such as B3LYP and PBE cannot describe the correlation between distant electrons either, so they contain almost none of it. D3(BJ) makes up for this by adding to the total energy a correction that is calculated only from the distances between atoms:

E<sub>disp</sub> = −Σ<sub>A&lt;B</sub> [ s<sub>6</sub> C<sub>6</sub> / (r<sup>6</sup> + f<sup>6</sup>) + s<sub>8</sub> C<sub>8</sub> / (r<sup>8</sup> + f<sup>8</sup>) ]

C<sub>6</sub> and C<sub>8</sub> are coefficients for each pair of atoms (they change slightly with the number of atoms bonded around each atom), f = a<sub>1</sub>√(C<sub>8</sub>/C<sub>6</sub>) + a<sub>2</sub> is the "damping" distance that keeps the correction from becoming too large at short range, and s<sub>6</sub>, s<sub>8</sub>, a<sub>1</sub>, a<sub>2</sub> are parameters determined for each functional (Grimme et al., papers of 2010 and 2011).

**How to use**

1. Load a molecule. To see the force between molecules, load a dimer (a structure with two molecules side by side).
2. Choose HF or DFT in "Theory". For DFT, choose a functional that has D3(BJ) parameters (PBE, PBE0, B3LYP, BLYP, BP86, ωB97X).
3. Open "Advanced settings" and set "Dispersion correction" to "D3(BJ)".
4. Run ① Calculate energy levels, ② Geometry optimization, ③ Vibrational analysis, ⑤ Scan and so on as usual. The correction is included in all of them.
5. The "Method" line in "Energy levels" shows "D3(BJ)". Below the setting, the correction energy E<sub>disp</sub> of the last calculation is shown in eV, Hartree and kJ/mol.

**What the numbers mean**

- The total energy shown includes E<sub>disp</sub>. The value without the correction is "total energy − E<sub>disp</sub>".
- E<sub>disp</sub> is always negative (attractive). It also acts between the atoms within one molecule, so it is not 0 even for an isolated molecule.
- The interaction energy between molecules is "energy of the dimer − energies of the separate molecules". The attraction between molecules, which is too weak (or even becomes a repulsion) with HF or B3LYP, appears properly with D3(BJ).
- The correction does not change the electron distribution, so for the same structure the orbital energies and shapes and the dipole moment are the same as without it (ωB97X is an exception: the functional itself changes, so the orbitals change too; see the note below). What changes is the energy, the forces (the result of a geometry optimization), and the frequencies together with the shapes of the vibrations.

**Limits and notes**

- It cannot be used with MP2, CCSD or CCSD(T), because these electron-correlation methods already contain dispersion.
- It cannot be used with SVWN (LDA), M06 or M06-2X, which have no D3(BJ) parameters.
- If you choose D3(BJ) with ωB97X, the functional itself changes. The calculation uses ωB97X-D3(BJ), which was made together with D3(BJ) (ωB97X-V without VV10), and the "Method" line also shows "ωB97X-D3(BJ)". The difference in total energy from ωB97X without the correction is therefore as large as about 1 eV for water, and it is not the dispersion energy. The dispersion energy is the separately shown E<sub>disp</sub> (about −0.016 eV for water). Compare total energies only between calculations with the same settings.
- The three-body term (a correction between three atoms) is not included. The elements covered are H to Rn.
- With a small basis set, the attraction between molecules comes out too large because of the basis set superposition error (BSSE). For quantitative comparisons use a basis set of about def2-TZVP quality.
- To find the distance between the molecules of a dimer, draw the curve with ⑤ Scan rather than using geometry optimization ("Weakly bound dimers" in "Limitations").

### Coordinate scan, transition states and reaction paths (IRC)

**What you can learn**

In a chemical reaction, the arrangement of the atoms moves from one energy "valley" (the reactants) over a "pass" (the transition state) into another "valley" (the products). In OrbiTUS 0.3.0, three calculations let you explore these passes and valleys.

- **Scan**: changes one bond length, bond angle or dihedral angle in equal steps, calculates the total energy at each step and draws a curve. For the rotation about the C–C axis of ethane (a dihedral angle), the staggered form is a valley and the eclipsed form a peak, and the difference is the rotational barrier.
  - **Rigid**: only the chosen coordinate changes; the other bond lengths and angles stay as they are. This is fast, but because the other coordinates do not relax, peaks come out higher than they really are.
  - **Relaxed**: at each point only the chosen coordinate is fixed and the other coordinates are optimized. This takes longer, but the curve is close to the path of the real reaction.
- **Transition-state search**: starting from the working structure, looks for an energy pass (a point that is the top of a hill in one direction only and the bottom of a valley in all others). The structure found is always checked by calculating its frequencies. With exactly 1 imaginary frequency it is reported as a "transition state", with 0 as a "minimum" (it fell into a valley), and with 2 or more as a "higher-order saddle point".
- **Reaction path (IRC, intrinsic reaction coordinate)**: follows the steepest descent from the transition state into the valleys on both sides. The reaction coordinate s on the horizontal axis is the mass-weighted distance moved by the atoms (amu^1/2 Bohr). You get the structures of both ends, their differences from the transition state (barrier heights), and the difference between the ends (reaction energy).

**How to use**

1. Load a molecule and choose the theory (HF or DFT) and the basis set.
2. **Scan**: click "⑤ Scan" on the left. In the dialog, choose "Bond length", "Bond angle" or "Dihedral angle", and choose the atoms from the lists (if you first click atoms in order in the 3D view, those atoms are selected: 2 atoms for a bond length, 3 for a bond angle, 4 for a dihedral angle). Choose the start and end values, the number of points, and "Rigid" or "Relaxed", and click "Start scan".
3. In the "Scan" tab, click a point of the curve to show the structure of that point in the 3D view. "Use this structure" makes it the working structure. "Use the highest point" of a relaxed scan is a good starting point for a transition-state search.
4. **Transition-state search**: make a structure close to the transition state (the highest point of a scan, or a structure built from a textbook figure) the working structure, and click "⑦ Transition-state search" in "Advanced" on the left. When it finishes, the "Reaction path" tab opens and shows the verdict (transition state, minimum or higher-order saddle point) and the imaginary frequency. "Show the reaction-coordinate vibration" animates the imaginary vibration (the motion along the reaction).
5. **IRC**: when the verdict is "transition state", click "Follow the reaction path (IRC)". You can follow the reaction with the energy curve, the play button and the slider. Click a point of the curve to show its structure.
6. "Use the structure of end A" and "Use the structure of end B" make the structure of the reactants or products the working structure (you can then run a geometry optimization or a vibrational analysis). "Back to the transition state" returns to the transition state and to its orbital and vibration results.
7. The lower graph shows the interatomic distances that change most along the path. For reactions in which distances hardly change, such as a rotation about a dihedral angle, switch to "Angles, dihedrals" to see the angles that change.
8. "Save CSV", "Save XYZ" and "Save figure" save the results in the results folder. The XYZ file contains the frames one after another, so other molecular viewers can animate it.

**What the numbers mean**

- Barriers are shown in kJ/mol (with eV beside them). 1 eV = 96.485 kJ/mol.
- For HCN ⇌ HNC (HF/STO-3G), the imaginary frequency is about 1249i cm⁻¹, the barrier is about 290 kJ/mol for HCN → HNC and about 209 kJ/mol for HNC → HCN, and the reaction energy is about 81 kJ/mol (the basis set is small, so these do not agree with experiment).
- Imaginary frequencies are shown with "i" (in the calculation they are treated as negative numbers). An imaginary frequency with an absolute value below 20 cm⁻¹ is regarded as numerical error and is not counted (it is shown as a note).
- End B of the IRC is the side reached by moving along the imaginary vibration of the transition state in the positive direction. The vertical axis has its 0 at the lower end.
- When a transition-state search ends with the verdict "transition state", the vibration tab also says that there is one imaginary frequency and that the direction of this vibration is the reaction coordinate.
- The frequencies from a transition-state search are treated in the same way as the results of ③ Vibrational analysis. IR, Raman and Thermochemistry in the "Vibrations" tab work as they do after ③ (thermochemistry leaves out the imaginary vibration and shows a warning). "Back to the transition state" restores these too.
- A structure whose gradient is not 0 (such as a point in the middle of a scan) is not a stationary point, so it is not reported as a transition state even if it has an imaginary frequency. The frequencies of such a structure have no strict meaning. Run a geometry optimization or a transition-state search first.

**Limits and notes**

- The transition-state search and the IRC work only with HF and DFT (they need the analytical Hessian, the second derivatives). They cannot be used with MP2 / CCSD / CCSD(T) or with restricted open-shell calculations (ROHF / ROKS). The relaxed scan cannot be used with MP2 / CCSD either (the rigid scan can).
- Bond lengths and angles that are part of a ring, such as a benzene ring, cannot be scanned (moving only a part of the ring would break other bonds).
- If the starting structure is not close to the pass, a transition-state search can fall into a valley and end in a "minimum". In that case start again, for example from the highest point of a relaxed scan.
- A scan moves the side of the chosen coordinate that has fewer atoms. The center of mass and the orientation of the working structure do not change.
- "Use this structure" and "Use the structure of end A / end B" do not symmetrize the atoms (the point group is determined with a tolerance of 0.01 Å). As when a file is loaded, the whole molecule is placed again with its symmetry axes along x, y and z, but the view on the screen does not change. The results for energy levels and vibrations are cleared; the scan and IRC results stay.
- If the set of atoms selected in the 3D view cannot be moved in a scan (atoms that are not bonded, a bond in a ring, a dihedral angle with atoms on a straight line), the dialog shows the reason at once.
- If the IRC stops making progress partway on one side, the rest is found with an ordinary geometry optimization. If that does not finish either, the side is marked "Incomplete" and the path calculated so far is kept. The barrier and the reaction energy of that side are then only reference values. If the calculation stopped, use "Follow again with a step of … Å" to make the step smaller (if this happens with DFT, trying the same reaction with HF is another option). If the maximum number of steps was reached, use "Follow again with at most … steps", or take the structure at the incomplete end and optimize it.
- If you cancel an IRC during the second direction, the finished path of the first direction is kept as "One side only (canceled)".
- The transition-state search and the IRC also work with a solvent (IEF-PCM) and with the dispersion correction (D3(BJ)).

### CASSCF: choosing an active space and calculating a multiconfigurational wavefunction

The HF method assumes that the electrons take only one configuration (which orbital holds how many electrons). This approximation fails for molecules in which a bond is about to break, and for molecules such as twisted ethylene in which two orbitals are close in energy. In the CASSCF method you choose some orbitals around the HOMO and the LUMO (the **active space**), and all ways of placing the electrons in them are considered and mixed.

#### How to use

1. Load a molecule, set the theory to "HF" and run ① Calculate energy levels (for an open-shell molecule, set the method to "Restricted" or "Restr. open-shell (ROHF/ROKS)").
2. Click "⑨ CASSCF (choose the active space)" in "Advanced". The "Energy levels" tab changes to the **mode for choosing the active space**.
3. Click the line of a level to put its orbitals into the active space (green band and check mark). Click again to take them out. Degenerate orbitals (such as a pair of π orbitals) are always chosen as a whole set. When a π pair of an open-shell molecule appears as two separate lines (with the same label), the two are also chosen together.
4. Click the small ○ to the right of a level to show the shape of the orbital in 3D (for a degenerate level, each click shows the next orbital).
5. For levels that have almost the same energy and whose lines overlap (such as 1π<sub>u</sub> and 3σ<sub>g</sub> of O<sub>2</sub>), the band is dotted and the number of levels is shown in the ○. Click the line or the ○ to open a small list, in which you can put each level in or out with a check box and look at its shape with "Show shape".
6. The field above the diagram shows, for example, "Active space CAS(6 electrons, 6 orbitals)": the numbers of electrons and orbitals, the number of determinants and an estimate of the time. The initial choice is the π orbitals for a planar molecule and HOMO−1 to LUMO+1 for all others. The buttons "HOMO−1 to LUMO+1", "HOMO−2 to LUMO+2" and "π orbitals" (planar molecules only) choose a whole set at once.
7. If needed, choose "Do not optimize the orbitals (CASCI)", the spin 2S and the number of states, and click "Run". The results appear in the "CASSCF" tab.

#### How to read the results

- **Energy**: the total energies of CASSCF and HF, and their difference ΔE = E(CASSCF) − E(HF). "reference" in the "Method" line is the calculation of ① that was actually used (RHF or ROHF). When CASSCF is run with the same spin, ΔE is the stabilization due to the mixing of configurations within the chosen active space (**static correlation**). Correlation beyond the active space (dynamic correlation) is not included, so this is different from the correlation energy of MP2 or CCSD.
  - When the spin 2S differs from ① (for example a singlet calculated from the ROHF of the triplet), ΔE is an energy difference between different spin states, so it is not a value of static correlation alone.
  - In CASCI the orbitals stay those of ①, and only part of the static correlation is included. In CASSCF with 2 or more states, averaged orbitals are used, so the energy of the ground state is slightly higher.
  The text below ΔE explains these differences for the type of calculation you ran.
- **Natural orbitals and occupation numbers**: the orbitals that diagonalize the one-electron density matrix of CASSCF (natural orbitals), and the number of electrons in each (0–2). In HF every orbital has 2 or 0 (1 for the orbitals of unpaired electrons in an open shell), but in CASSCF there are intermediate values such as 1.94 or 0.06. The reference values for comparison are 2 and 0 for closed-shell orbitals and 1 for orbitals of unpaired electrons.
  - Occupation numbers close to 2 or 0 (1.9 or more, 0.1 or less): the state is described almost completely by the single configuration of HF.
  - About 1.8 or 0.2: several configurations are mixed.
  - 1.0 and 1.0: a biradical with one electron in each of two orbitals (such as ethylene twisted by 90°). One configuration cannot describe it at all.
  Click an orbital to show its shape in 3D.
- **Main configurations**: how the electrons are placed in the natural orbitals of the active space (from the left, in descending order of occupation number), with the weight (%). "2 2 2 0 0 0" is the same configuration as HF, and "2 2 0 2 0 0" is one in which 2 electrons have moved to a higher orbital. ↑ and ↓ stand for one electron (α spin and β spin).
- **States** (with 2 or more states): the energies of the ground state and the excited states, and the excitation energies.

- **Yellow notes** appear when the result differs from the active space you chose.
  - "Orbitals of the active space were exchanged during the orbital optimization": during the orbital optimization, an orbital you did not choose entered the active space and one you chose left it. The natural orbitals in the table are not the orbitals you chose. Choose whole degenerate sets (shells), take equal numbers of orbitals on the HOMO side and the LUMO side, use "π orbitals" for a planar molecule, or calculate with CASCI.
  - "The natural orbitals do not have the full symmetry of the molecule": for example, orbitals that should be degenerate have different occupation numbers, or a label cannot be determined. Either the calculation converged to a symmetry-broken solution, or the calculated state is itself degenerate (a Π state, for example) and the result is one of its components.
  - "State … is part of a …-fold degenerate level": the number of states ends in the middle of a degenerate excited state. Change the number of states to the number shown.
  - If an empty orbital of the same symmetry has only changed its shape, only an explanation in a blue box appears (this is common, and the result can be read as usual).

#### Examples

| Molecule (basis set) | Active space | Occupation numbers | How to read it |
|---|---|---|---|
| N<sub>2</sub> (STO-3G) | CAS(6, 6) | σ 1.98, π 1.93 × 2, π* 0.07 × 2, σ* 0.02 | triple bond, static correlation is small |
| Ethylene (planar, def2-SVP) | CAS(2, 2) | π 1.91, π* 0.09 | almost the HF configuration |
| Ethylene (twisted by 90°, STO-3G) | CAS(2, 2) | 1.00, 1.00 | biradical |
| O<sub>2</sub> (triplet, ROHF, STO-3G) | CAS(8, 6) | 1.96, 1.96 × 2, 1.04 × 2, 0.04 | ⟨S²⟩ = 2.00 (triplet) |

#### Limits

- CASSCF can start only from HF orbitals (RHF / ROHF). It cannot be used with DFT, MP2, CCSD or unrestricted (UHF) settings, or with a solvent (PCM).
- The active space can have up to 12 orbitals in CASSCF and up to 14 in CASCI. With more orbitals the number of determinants grows so quickly that the calculation would not finish.
- Active spaces that mix σ and π orbitals (for example HOMO−1 to LUMO+1 of benzene) take long to converge, and the orbitals are more likely to be exchanged or the symmetry to be broken. For planar molecules, choosing with "π orbitals" is fast and gives a result with a clear meaning.
- For an unbalanced active space, a symmetry-broken solution with an even lower energy may exist. The app starts from the symmetric orbitals of ①, so it usually converges to the symmetric (chemically meaningful) solution.
- The states are not labeled with term symbols. Geometry optimization with CASSCF, bond-length scans with CASSCF, and dynamic-correlation corrections such as NEVPT2 are not possible in this app.
- When the dispersion correction is on, the CASSCF and HF energies are values without the correction (the difference ΔE is not affected).

### Walsh / correlation diagram (orbital correlation)

The app changes the structure little by little, runs an SCF at each point, and draws a diagram in which the molecular orbital energies are connected by lines. Start it with "⑩ Walsh / correlation diagram" in "Advanced" on the left; the result appears in the "Orbital correlation" tab on the right.

**Two ways to use it**

- **Change a coordinate (Walsh diagram)**: changes one bond length, bond angle or dihedral angle from a start value to an end value. If you open the H–O–H angle of H₂O from 90° to 180°, you can see how the 3a₁ orbital of the bent molecule (C₂ᵥ) goes up to the 1πᵤ orbital of the linear molecule (D∞h). For AX₃ molecules such as NH₃ you can also choose the "umbrella angle" (the angle between a bond and the threefold axis; planar at 90°).
- **Connect two structures (correlation diagram)**: interpolates the structures between the working structure and a second structure. The second structure can be pasted as XYZ, read from a file, or chosen from the sample molecules. The atoms must be in the same order. Orientation and position are aligned automatically. If there is a central atom (as in CH₄), the interpolation changes only the directions of the bonds and keeps the bond lengths.

**How to read the diagram**

- The horizontal axis is the coordinate that was changed (or the interpolation fraction, 0–1), and the vertical axis is the orbital energy (eV).
- The color of a line is the irreducible representation in the point group common to the whole path (for example C₂ᵥ when the angle of H₂O changes). Lines of the same color do not cross (noncrossing rule). Lines of different colors may cross.
- The labels at the left and right ends are the irreducible representations of the point group of each end structure (for example left 3a₁ → right 1πᵤ).
- Solid lines are occupied orbitals, dashed lines are virtual orbitals, and the thick line is the HOMO.
- Click on a line to show that orbital at the structure of that point in the 3D view. The slider and "▶ Play" move the structure along the path.
- "Correlation of the irreducible representations" below the diagram is a table read from the connections of the lines. It also shows whether it agrees with the correlation table of CrystOD.
- In the "Total energy" graph you can compare the sum of the occupied orbital energies (Walsh rule) with the total energy. The Walsh rule is a qualitative guide: it can predict the trend of the shape, but not the value of the angle.

**Notes**

- Lines are connected by the overlap of the orbitals at neighboring points. For this comparison, the basis functions (atomic orbitals) are taken to move with the atoms, so the lines are the same whichever atom moves, and also when the whole molecule is translated or rotated. Where the correspondence is not clear, points are added automatically (up to 10). All orbitals are followed, including high ones that are not drawn, so the lines of the same irreducible representation keep their energy order at every point, including the orbitals not drawn (noncrossing rule). An orbital that comes down from above and enters the displayed range (the number of virtual orbitals) partway is also drawn as a line.
- If the atom order of the second structure does not correspond to the working structure (for example, an H of C₂H₄ is bonded to the C on the other side), the app shows which atoms to exchange and does not calculate.
- Even if MP2 or CCSD is selected, the diagram is drawn with HF orbitals and energies.
- With a solvent, both the total energy and the orbital energies include its effect. The dispersion correction D3(BJ) changes only the total energy, not the orbital energies.
- The calculation takes as long as repeating the SCF for the number of points (a few seconds for H₂O, HF/STO-3G, 19 points).
- For structures in which a degenerate set of orbitals is only partly filled (HF of twisted C₂H₄, linear NH₂ and others), the SCF solution has a lower symmetry than the arrangement of the nuclei, and orbitals with the same label (such as 2e) do not have equal energies. These points are marked ▲ in the diagram, with an explanation below. CASSCF (⑨) is better suited for treating a degenerate set evenly.
- The diagram can be saved as PNG with "Save figure", the numbers with "Save CSV", and the structures of the path with "Save XYZ".

### Ligand field and interaction diagram: building molecular orbitals from fragment orbitals

The molecular orbitals of a complex form when the orbitals of the metal ion and of the ligands mix. The app divides the molecule into two parts (**fragments**), calculates the orbitals of each separately, and finds how much of each fragment orbital the molecular orbitals contain. From an actual calculation it draws the "orbital interaction diagram" of the textbooks (fragment A on the left, the molecule in the center, fragment B on the right) and the "d-orbital splitting" diagram of crystal-field and ligand-field theory.

#### How to use

1. Load a molecule, set the charge and the spin, and run ① Calculate energy levels. For a complex ion, do not forget the charge (−2 for [TiF<sub>6</sub>]<sup>2−</sup>).
2. Click "⑪ Ligand field and interaction diagram" in "Advanced" to open the dialog for choosing the fragments.
   - **Metal + ligands** (molecules with one transition-metal atom): A = the metal ion, B = all ligands. For common ligands such as F<sup>−</sup>, Cl<sup>−</sup>, CN<sup>−</sup>, H<sub>2</sub>O, NH<sub>3</sub> and CO, the charge is filled in automatically. For an unknown ligand, enter the "Charge of one ligand". The charge of the metal (oxidation state) and the number of d electrons are shown, as in "Ti⁴⁺: d⁰". A warning appears for an oxidation state whose number of d electrons is not 0–10 (such as Ti⁶⁺ when the charge of the molecule is left at 0).
   - **Split into two**: check the atoms that go into A (the rest are B). You can also click atoms in the 3D view and then click "Put the atoms selected in 3D into A". For water, A = O and B = H<sub>2</sub>.
3. Check the charge and the spin 2S of each fragment and click "Run". The charges must add up to the charge of the molecule. If the structure and the settings are the same as in ①, the orbitals of ① are used for the molecule, so only the SCF of the two fragments has to be calculated. The results appear in the "Ligand field" tab.
4. For a molecule with one transition-metal atom, "d-orbital splitting" in the "Ligand field" tab is available after ① alone.

#### How to read the interaction diagram

- The orbital energies of fragment A are on the left, those of the molecule in the center, and those of fragment B on the right.
- A line shows how much of a fragment orbital is in the molecular orbital. The thicker the line, the larger the share; A is blue and B is orange. The slider "Lines ≥" hides the lines of small shares.
- The shares are of the **Mulliken type** (the overlap part of two orbitals is divided half and half). The orbitals of different fragments are not orthogonal, so the share of a single combination can exceed 100 % or be negative (especially for diffuse virtual orbitals). For one molecular orbital, the sum over all of them is always 100 %.
- Hold the pointer over a level to see its composition. Example: "2t<sub>2g</sub>: Ti⁴⁺ 3d(t<sub>2g</sub>) 88 %, F<sub>6</sub><sup>6−</sup> t<sub>2g</sub> 13 %". Click a level to show the shape of the orbital in 3D. Fragment orbitals are shown at their position in the molecule.
- "Valence" and "All" change the displayed range. Zoom with the wheel and move with a drag.
- A one-atom fragment (such as a metal ion) is calculated with a **spherically averaged configuration**. In Fe²⁺, for example, the 6 electrons are distributed evenly over the 5 d orbitals (1.2 in each). The 5 d orbitals then have the same energy, which makes it easy to see how they split into t<sub>2g</sub> and e<sub>g</sub> in the molecule. A fractional occupation such as 1.2 is shown as a number instead of arrows. In this case the spin 2S is used only to check whether the number of electrons is even or odd.
- In fragments of several atoms, too, when a degenerate level is only partly filled (the e of H<sub>3</sub> when NH<sub>3</sub> is split into N + H<sub>3</sub>, the π<sub>g</sub> of O<sub>2</sub> when CO<sub>2</sub> is split into C + O<sub>2</sub>), the electrons of that level are distributed evenly. Filling only one component would break the symmetry, and the result would depend on the orientation of the molecule. This occupation is an average of configurations, not a single state, so the total energy of the fragment is higher than that of an ordinary SCF solution (by 0.14 Hartree for H<sub>3</sub> with HF/def2-SVP). The difference is calculated and shown in a note.
- **Charged fragments** (such as Ti⁴⁺ and F<sub>6</sub><sup>6−</sup>) are calculated with nothing around them. A bare metal ion does not feel the electric field of the negative charges of the ligands, so its levels are tens of eV deeper than in the molecule (−53 eV for the 3d of Ti⁴⁺ with B3LYP/def2-SVP, −36 eV for the 3d of Cr³⁺ with HF/def2-SVP). Anions that consist only of ligands are shifted up instead. The diagram therefore shifts the columns of charged fragments so that the d orbitals of the metal ion and the occupied orbitals of the ligands lie near the molecular orbitals they enter. The shift is written above the column, as in "shifted by +61.7 eV". "Absolute energies" shows the values without the shift. The shift does not change the composition (the thickness of the lines).

#### How to read the d-orbital splitting

- "Spherical (barycenter)" on the left is the average energy of the 5 d levels. The d levels are chosen for each irreducible representation in descending order of d share, so that the total number of their electrons equals the number of d electrons of the metal (8 for d⁸ in Au³⁺). On the right are the levels split by the symmetry of the molecule, with the irreducible representation (t<sub>2g</sub>, e<sub>g</sub>, e, t<sub>2</sub> and so on), the degeneracy, the d share and the electron occupation.
- The **ligand-field splitting Δ** is shown in eV and cm<sup>−1</sup>. Δ is defined by the names of the two sets, and its sign is kept.
  - Octahedral: Δo = ε(e<sub>g</sub>) − ε(t<sub>2g</sub>).
  - Donor atoms at the positions of a regular octahedron but a lower point group for the whole molecule ("octahedral coordination"): Δo (average) = average of the 2 levels from e<sub>g</sub> − average of the 3 levels from t<sub>2g</sub>.
  - Tetrahedral: Δt = ε(t<sub>2</sub>) − ε(e).
  - Square planar (D<sub>4h</sub>): Δ = ε(b<sub>1g</sub>) − ε(b<sub>2g</sub>) (the difference between d(x²−y²) and d(xy)).
  - Other shapes: the difference between the highest level and the one below it (a rough guide).
- When the order is the reverse of what crystal-field theory predicts (in [ZnCl<sub>4</sub>]<sup>2−</sup> with HF, e is above t<sub>2</sub>), Δ is negative and a warning says so. For d¹⁰ complexes, in which all d orbitals are filled, the app also says that this is not a ligand-field splitting in the usual sense.
- **Inverted ligand field**: in late transition metals with a high oxidation state, such as Au(III) and Cu(III), the metal–ligand bond is strongly covalent, and much of the d(x²−y²) character moves into an occupied bonding orbital. The bonding b<sub>1g</sub> then has the largest d share, but the level that fits d⁸ is the empty antibonding b<sub>1g</sub> (in [AuCl<sub>4</sub>]<sup>−</sup> with B3LYP/def2-SVP it has 39 % d, and the bonding one 56 % d). Δ is therefore calculated with the antibonding level (8.73 eV); the bonding level is also shown, as a gray level and as a row of the table with its d share, and a warning says that this is the limit of what the simple ligand-field picture can describe. When no choice makes the number of electrons agree with the number of d electrons (the ligands donate or accept electrons, or the charge or spin was entered wrongly), Δ is not shown and the app says so.
- For each d level, the table shows the shares (Löwdin) of metal d, metal s and p, ligand σ type (s, and p pointing toward the metal) and ligand π type (p perpendicular to the direction of the metal). The text of the notes is made from these numbers.
- Click a level or a row of the table to show that molecular orbital in 3D.
- **When an open-shell complex is calculated with an unrestricted method (UHF / UKS)**, the diagrams and Δ of α spin and β spin are shown side by side and are not combined into one value. Occupied d orbitals are lowered strongly by the exchange interaction with d electrons of the same spin, so the α and β values differ greatly ([CrF<sub>6</sub>]<sup>3−</sup> with HF/def2-SVP: α 24.40 eV, β 1.08 eV). Neither value is the Δ of ligand-field theory: the occupied d levels are lowered by exchange, and the empty levels are virtual orbitals, which represent the level of one added electron. The Δ to compare with a spectrum is a d–d excitation energy (for an octahedral d³ complex, for example, the first spin-allowed absorption band is Δo); the button "Calculate d–d excitation energies with ⑥ Excited states…" opens ⑥.
- The orbital energies of restricted open-shell calculations (ROHF / ROKS) depend on how the open-shell Fock operator is defined (in PySCF, the average of the α and β Fock matrices), so Δ is only a rough guide.

#### Examples (B3LYP/def2-SVP)

| Complex | Shape | Levels (bottom → top) | Δ |
|---|---|---|---|
| [TiF<sub>6</sub>]<sup>2−</sup> (d⁰) | regular octahedron O<sub>h</sub> | t<sub>2g</sub> → e<sub>g</sub> | Δo = 2.68 eV (21,591 cm<sup>−1</sup>) |
| TiCl<sub>4</sub> (d⁰) | regular tetrahedron T<sub>d</sub> | e → t<sub>2</sub> | Δt = 0.73 eV |
| Cr(CO)<sub>6</sub> (d⁶) | regular octahedron O<sub>h</sub> | t<sub>2g</sub> (occupied) → e<sub>g</sub> | Δo = 7.40 eV |
| Ni(CO)<sub>4</sub> (d¹⁰) | regular tetrahedron T<sub>d</sub> | e → t<sub>2</sub> (both occupied) | Δt = 1.25 eV |
| [PtCl<sub>4</sub>]<sup>2−</sup> (d⁸) | square planar D<sub>4h</sub> | a<sub>1g</sub> → b<sub>2g</sub> → e<sub>g</sub> → b<sub>1g</sub> | Δ = ε(b<sub>1g</sub>) − ε(b<sub>2g</sub>) = 4.64 eV |
| [AuCl<sub>4</sub>]<sup>−</sup> (d⁸) | square planar D<sub>4h</sub> | b<sub>2g</sub> → e<sub>g</sub> → a<sub>1g</sub> (occupied) → b<sub>1g</sub> (empty, antibonding) | Δ = 8.73 eV (with the warning about an inverted ligand field) |

#### Notes

- The Δ given here is a **difference of orbital energies**. It is not the same as the spectroscopic Δ obtained from an absorption spectrum (d–d transitions), because it does not contain, for example, the change of the electron–electron repulsion when the electron moves. For a Δ to compare with experiment, calculate the d–d excitation energy with ⑥ Excited states or ⑨ CASSCF. The value also depends on the DFT functional and the basis set. Hartree–Fock gives virtual orbital energies that are too high, so a Δ that involves empty levels tends to be too large.
- When an anionic complex is calculated in the gas phase, all orbital energies are shifted up and the HOMO can become positive (the electron is not bound). Setting a "Solvent" reduces this shift. Differences such as Δ are little affected by it. The dispersion correction D3(BJ) is a term added to the energy afterwards, so it does not change the orbitals or Δ.
- The d share is not 100 % because the orbitals of the metal and the ligands are mixed (covalency). Use the table and the notes to see what is mixed into each set (ligand σ or π type, metal s and p).
- The SCF solution can break the symmetry of the molecule (in gas-phase [MnF<sub>6</sub>]<sup>4−</sup> with UKS, the e<sub>g</sub> levels, which should have the same energy, are split by 0.35 eV). A warning then appears. Compare α and β when you read the diagram, or calculate again with a structure whose symmetry has been lowered on purpose.

#### Limits

- The interaction diagram can be drawn only with restricted methods (RHF / RKS; ROHF / ROKS for fragments with an odd number of electrons). With unrestricted settings only "d-orbital splitting" is available.
- At most two fragments are possible. The d-orbital splitting is shown for molecules that contain exactly one transition-metal atom.
- **Complexes whose donor atoms form a regular octahedron but whose overall point group is lower**: in the sample [Co(NH<sub>3</sub>)<sub>6</sub>]<sup>3+</sup>, the 6 N atoms are at the positions of a regular octahedron, but because of the directions of the NH<sub>3</sub> hydrogens the point group of the whole molecule is S<sub>6</sub>. The shape is shown as "octahedral coordination (donor atoms at the corners of a regular octahedron)" (point group S<sub>6</sub>), and the d levels are labeled in S<sub>6</sub>: a<sub>g</sub> + e<sub>g</sub> from t<sub>2g</sub>, and e<sub>g</sub> from e<sub>g</sub> (which one comes from t<sub>2g</sub> is decided from the shape of the d orbitals). Δo is the difference between the average energies of the 2 levels from e<sub>g</sub> and the 3 levels from t<sub>2g</sub>. The width of the very small splitting among the 3 levels from t<sub>2g</sub> (much smaller than 0.1 eV) is also shown.
- The point group of the sample [Fe(H<sub>2</sub>O)<sub>6</sub>]<sup>2+</sup> is T<sub>h</sub> (order 24), and its d levels are labeled e<sub>g</sub> and t<sub>g</sub> (corresponding to e<sub>g</sub> and t<sub>2g</sub> of O<sub>h</sub>). It is high spin (2S = 4), so with the settings of the sample (unrestricted) the α and β d levels are shown side by side, and the interaction diagram can be drawn only when the method is set to "Restricted".
- Molecules that are hard to divide into fragments (divisions that cut a covalent bond) can be calculated, but the results must be read with care.

### Crystals (band structure and density of states)

Besides molecules, the app can calculate periodic crystals. The electronic structure of a crystal is calculated with the periodic boundary conditions of PySCF (KRKS, GTH pseudopotentials, and FFTDF, which represents the density with plane waves).

#### Loading a crystal

- Choose one from the group **Crystals** at the bottom of "Samples" (diamond, silicon, germanium, GaAs, ZnS, NaCl, LiF, MgO, aluminum, graphene, and two hydrogen chains).
- With "Open file" or by dropping a file, you can load **CIF** (`.cif`) and **POSCAR** (`POSCAR`, `CONTCAR`, `.vasp`; files with a line of element names, as in VASP 5 and later).
- The calculation uses the primitive cell (the unit cell with the fewest atoms). The space group is determined with spglib (tolerance 0.001 Å).
- Above the 3D view, **Primitive cell / Conventional cell** switches the unit cell, **Periodic images** shows the atoms on the faces, edges and corners of the cell, and **2×2×2** shows two cells in each direction.
- The "Structure" tab shows the space group, the crystal system, the lattice constants, the distance and number of the neighboring atoms, and the fractional coordinates. "Save as CIF" and "Save as POSCAR" save the primitive cell.
- Layers (graphene) and chains (hydrogen chains) are treated as three-dimensional cells with a gap of about 10 Å in the vacuum directions. No k points are taken along the vacuum directions.
- Crystals with site occupancies other than 1 (disordered crystals) and crystals with more than 16 atoms in the primitive cell cannot be calculated.

#### Calculation settings

When you load a crystal, the calculation settings on the left change to those for crystals.

- **Functional**: LDA or PBE.
- **Basis set**: GTH-SZV (minimal basis; 2s and 2p for C) or GTH-DZVP (with polarization functions).
  - For Be, Ca, Sr, Ba, Pd and the rare gases, the valence electrons fill all functions of the minimal basis, and no empty orbitals are left. Metals and bonds cannot be described correctly in this way, so even if you choose GTH-SZV, GTH-DZVP is used automatically for these elements only, and the result says so.
  - For Mg, the app uses a pseudopotential that treats only the two 3s electrons as valence electrons (GTH-q2, with 2s2p in the core) and the matching basis set (DZVP-MOLOPT-SR-GTH-q2, with 3p). The standard pseudopotential, which also treats core electrons as valence electrons, has sharp functions that need a cutoff of 300 Ha and cannot be calculated on a laptop (80 Ha is enough for q2). The result says which one was used.
  - If there is still no empty band (all basis functions are filled), the app shows "There are no empty bands in this basis set". Neither the band gap nor whether the crystal is a metal can then be decided, so choose GTH-DZVP.
- **Number of k points**: 2, 3, 4 (standard), 6 or 8 (to check the convergence of metals) per direction. More points are more accurate and take longer. For chains (one-dimensional), 4 times this number of k points is used. This setting is for the SCF of ①; the k points of ② and ③ are decided by the crystal.
- Advanced settings: plane-wave cutoff (the automatic value is decided for each element: 80 Ha for C, Si, Ge, Al and others, 120 Ha for Li, O, F, H, Zn, Ga and others, 200 Ha for Na and Be, 80 Ha for Mg (GTH-q2); when a crystal contains an element for which PySCF has only the MOLOPT version of the basis set, such as K, Br or a transition metal, that version is used for all elements except Mg, and the value becomes 300 Ha with Na and 200 Ha with F; you can also choose a value from 60 to 300 Ha yourself), and smearing (the width of the Fermi distribution that makes the SCF of a metal converge; the automatic value is 0.2 eV).
- The solvent and dispersion-correction settings are for molecules and are not used for crystals (the result says that they were not used).

#### ① Crystal SCF

The total energy (eV and Hartree, also per atom), the Löwdin charges, and the band gap (or that the crystal is a metal, with the Fermi level) appear in the "Band structure" tab. The orbital energies of a crystal have no vacuum reference, so they are shown with the valence-band maximum (for a metal, the Fermi level) at 0 eV.

- The band gap given here is "the value found at the k points of the SCF and at the symmetry points". Few k points are examined, so it is larger than the real gap. The "Band gap on the band path" that appears after ② (with the positions of the valence-band maximum and the conduction-band minimum) is more accurate; this is the one to quote.
- For **metals**, the total energy and the Fermi level are far off with few k points (for aluminum, the total energies with 4×4×4 and 8×8×8 k points differ by about 0.3 eV). Increase the number of k points and check that the total energy no longer changes. In ② and ③ the Fermi level is calculated again on a fine set of k points (16×16×16 for aluminum) and set to 0 eV.

#### ② Band structure

The bands are drawn along lines that connect the symmetry points of the Brillouin zone (Γ, X, L and so on; the path of seekpath).

- Blue lines are occupied bands and orange lines are empty bands. The app also shows whether the gap is indirect or direct, and the positions of the valence-band maximum and the conduction-band minimum.
- At the symmetry points, the bands are classified by the **irreducible representations** of the space group of the crystal (in the notation of CrystOD; GM5+ is shown as Γ₅⁺). For example, the valence-band maximum of diamond is the threefold degenerate Γ₅⁺.
- For metals, 0 eV is the Fermi level calculated on the fine set of k points (the difference from the value with the coarse k points of the SCF is also shown). If ③ was calculated with a different set of k points, the bands are aligned to the Fermi level of ③, and a note says so.
- The names of the symmetry points follow the names of the irreducible representations (the standard setting of the space group). In triclinic and orthorhombic crystals they can be interchanged with respect to the names of seekpath; the text below the band diagram then says how.
- Click a row of the table or a green point of the diagram to show that **crystal orbital** in 3D. The app also says how the phase changes from one unit cell to the next at that k point (same sign, opposite sign, or rotated by so many degrees). Crystal orbitals that can be made real by a choice of phase (at Γ, X and similar points) are shown as Re ψ (yellow is positive, blue is negative); those that remain complex are shown as the probability density |ψ|². "1 unit cell / 2×2×2" chooses the displayed range.
- "Save CSV" saves the numbers of the bands, and "Save figure" saves the diagram.

#### ③ Density of states (DOS)

The density of states is calculated on a set of k points that the app chooses for each crystal, usually finer than that of the SCF. For insulators it has 8 points per direction (24 for chains, fewer for primitive cells with more than 4 atoms); for metals it is the fine set that is also used in ②.

- The projected density of states **for each element and orbital** (Löwdin) is drawn on top.
- For metals, 0 eV is the Fermi level calculated with the k points of this ③. The occupations, ICOOP / ICOHP and the 0 eV of the diagram all use the same Fermi level.
- **COOP / COHP**: for each pair of neighboring atoms (for example C–C 1.545 Å in diamond), shows at which energies the bonding (COOP > 0, −COHP > 0) and antibonding states lie. Click a row of the table to change the pair. The zero of energy in a crystal is not the vacuum level, so COHP is calculated with H − E_ref S for a chosen reference E_ref (the valence-band maximum; for metals, the Fermi level). ICOHP depends on this choice, but COOP does not. COOP and COHP are shown only for the minimal basis (GTH-SZV). The bonding analysis needs a minimal basis that is close to atomic orbitals; in a large basis with polarization functions, the way the electrons are divided among pairs of atoms loses its meaning. For example, for one nearest-neighbor C–C bond of diamond (4×4×4 k points, density of states 8×8×8, 80 Ha), GTH-SZV gives −ICOHP 12.6 eV and ICOOP 0.83, but GTH-DZVP gives −ICOHP −33.6 eV and ICOOP −4.05, which looks antibonding. For other basis sets the button "Run the SCF again with GTH-SZV" appears (for crystals with elements that automatically use a basis with polarization functions, such as Mg, COOP and COHP cannot be shown).
- **Sum rules**: you can check with numbers that the total density of states adds up to the number of electrons (up to 0 eV for metals, up to the middle of the gap for insulators; deviations up to ±0.02 electrons come from the different widths of the Fermi distribution and the Gaussian functions), that ICOHP summed over all pairs of atoms (including an atom with itself) gives the sum of the energies of the occupied bands, and that ICOOP summed over all pairs gives the number of electrons. Each is marked ✓ or ✗, and if there is a ✗, the warning "The sum rules are not satisfied" appears.
- For crystals in which the basis functions are almost linearly dependent (such as aluminum with GTH-DZVP), PySCF removes some combinations. The removed combinations are not states, so they are not included in the band diagram, the density of states or the sum rules.
- You can change the width σ of the Gaussian functions. "Save CSV" and "Save figure" save the results.

#### From molecules to crystals (hydrogen chain)

For the samples "Equally spaced hydrogen chain" and "Dimerized hydrogen chain", you can use "From molecules to crystals" in "Advanced" (the basis set is GTH-SZV).

- Ring molecules, made by cutting N unit cells from the chain and joining the ends (N = 6, 10, 14 and so on), are calculated with the same basis set, pseudopotential and functional as the chain.
- When the ring is turned by one unit cell, a molecular orbital is multiplied by e<sup>−i2πj/N</sup>. This j is calculated for each orbital, and the orbital energies of the ring are drawn as points at the wavenumber k = 2πj/(Na). The points lie on the band E(k) of the chain, and fill the band as N increases.
- The orbital energies of the molecule and the crystal have different references, so all levels of a ring are shifted by the same amount to put the lowest level at the bottom of the band. The shift is given in the table.
- In the dimerized chain (0.9 / 1.1 Å), a band gap opens at the zone boundary k = ±π/a (Peierls transition).

#### Calculation times (diamond, GTH-SZV, LDA)

With 2×2×2 k points, the SCF takes about 10 seconds and the band structure about 6 seconds. Even with 4×4×4 k points, the SCF takes less than 30 seconds (this varies with how busy the computer is).

#### Memory

- Before a crystal calculation starts, the expected memory for each of ①, ② and ③ is shown next to the expected time.
- A calculation that is expected to need more than 60 % of the memory of the computer is not run (when memory runs out, the whole computer can seem to freeze). The message then lists only the measures that help in that case: lower the cutoff, use fewer k points (only for ①; this setting does not affect the memory of ②, ③ or "From molecules to crystals"), or, if GTH-DZVP is selected, change to GTH-SZV. Mg, Be, Ca and others automatically use a large basis set, so changing the basis set does not reduce the memory for them.
- On computers with little memory (8 GB, 16 GB), the working memory that PySCF uses at one time is limited to 20 % of the memory. The results do not change.
- ② and ③ normally calculate many k points together. Only when this would need too much memory are they split into groups of 128 points (the results are the same and the time is longer). The log says which way was used.
- On computers with 8 GB and 16 GB, too, all 12 sample crystals are expected to run ①, ② and ③. Among metals that are not samples, only ② of Be (hcp) is expected to be refused with 8 GB (expected 5.2 GB, limit 4.8 GB). Nothing is refused with 16 GB. These are estimates made on this Mac (512 GB) by assuming a memory size of 8 GB or 16 GB; they have not been checked on real Macs with 8 GB or 16 GB. The estimates are 1.1–2.5 times the measured values and were never smaller than the measured values (49 measurements).

#### Sample crystals

The lattice constants are the values in the files. Most were entered as standard experimental values, but the source literature has not been checked yet. The hydrogen chains are models built with chosen distances between the atoms.

| Name | Space group | Lattice constant (value in the file) | Automatic cutoff |
|---|---|---|---|
| Diamond | Fd3̄m (227) | a = 3.567 Å | 80 Ha |
| Silicon | Fd3̄m (227) | a = 5.431 Å | 80 Ha |
| Germanium | Fd3̄m (227) | a = 5.658 Å | 80 Ha |
| Gallium arsenide | F4̄3m (216) | a = 5.653 Å | 120 Ha |
| Zinc sulfide (zinc blende) | F4̄3m (216) | a = 5.409 Å | 120 Ha |
| Sodium chloride | Fm3̄m (225) | a = 5.640 Å | 200 Ha |
| Lithium fluoride | Fm3̄m (225) | a = 4.026 Å | 120 Ha |
| Magnesium oxide | Fm3̄m (225) | a = 4.212 Å | 120 Ha (GTH-q2 for Mg) |
| Aluminum (metal) | Fm3̄m (225) | a = 4.050 Å | 80 Ha |
| Graphene (two-dimensional) | P6/mmm (191) | a = 2.46 Å, vacuum 15 Å | 80 Ha |
| Equally spaced hydrogen chain (model) | one-dimensional | H–H 1.0 Å, vacuum 12 Å | 120 Ha |
| Dimerized hydrogen chain (model) | one-dimensional | H–H 0.9 / 1.1 Å, vacuum 12 Å | 120 Ha |

#### Saved files (crystals)

| File | Content |
|---|---|
| `<name>-primitive.cif`, `<name>-primitive.vasp` | Primitive cell ("Save as CIF", "Save as POSCAR"). |
| `BANDS_<name>.csv` | Numbers of the bands (E − E_ref, eV). |
| `DOS_<name>.csv` | Density of states, projected density of states, COOP / COHP of the chosen pair. |
| `CO_k<k point>_band<number>.cube` | Crystal orbital. |

#### Limits for crystals

- Only small unit cells can be treated (up to 16 atoms in the primitive cell; above 8 atoms a note about time and memory appears). Crystals with site occupancies other than 1 (disordered crystals) cannot be treated.
- The only functionals are LDA and PBE. Band gaps come out too small. The gap with the minimal basis (GTH-SZV) is only a qualitative guide (for Si, 2.13 eV with GTH-SZV and PBE, and 0.54 eV with GTH-DZVP and LDA).
- Spin polarization, spin–orbit coupling, hybrid functionals, geometry optimization of crystals and phonons are not available.
- Only elements for which PySCF has a GTH basis set and pseudopotential can be used. Others (for example Pu and Eu) are refused when the file is loaded, with the reason.
- For elements that have no empty orbitals in the minimal basis (Be, Ca, Sr, Ba, Pd and the rare gases), a larger basis set is used automatically. For Mg, a pseudopotential that treats only the 3s electrons as valence electrons (GTH-q2) is used. The result says so in both cases.
- A calculation that is expected to need more than 60 % of the memory of the computer is not run (see "Memory"). The statements about 8 GB and 16 GB are estimates made by assuming the memory size.
- For metals, the total energy depends strongly on the number of k points (about 0.3 eV between 4×4×4 and 8×8×8 for Al). Increase the number of k points and check.
- The automatic cutoff was checked for the 12 samples (within 0.2 mHa per atom of calculations with 300 Ha, and within 1 meV for the gap; MgO was checked before the pseudopotential of Mg was changed to GTH-q2). Among compounds that are not samples, nonmagnetic NiO is an example with a difference of 0.5 mHa per atom.
- The estimated calculation times are rough (they can differ from the real time by a factor of 2–3).
- In the packaged app for macOS (both editions), the six crystal steps of the self-test pass: loading diamond, and for the hydrogen chain the SCF, the band structure, a crystal orbital, the density of states and "From molecules to crystals". Calculations of other crystals (diamond, silicon and others) have been run only from source. Crystal calculations have not yet been run on Windows.

<!-- EN-CHECK: crystal calculations on Windows (.exe): update after the first workflow run of 0.3.0 -->

## Where results are saved

Results are saved in the results folder, in one subfolder for each molecule. At first the results folder is `~/OrbiTUS` (`%USERPROFILE%\OrbiTUS` on Windows), so the results go to `~/OrbiTUS/<molecule name>/`. "Results folder" shows it in the Finder (File Explorer on Windows).

You can change the results folder in "Settings" at the top right of the window. Type the location of the folder or choose it with "Choose folder…", and then click "Change". "Reset to default" goes back to `~/OrbiTUS`.

- The change takes effect at once, and the same folder is used the next time you start the app. The subfolders for the molecules are made directly in the folder you chose (no folder called `OrbiTUS` is added).
- When you change the folder, earlier results stay in the old folder. The app never moves or deletes them.
- The folder cannot be changed during a calculation. Its name may contain spaces or Japanese characters.
- If the results folder cannot be used when the app starts (for example because a USB drive was removed), results are saved in the default folder for that session only, and the app says so on the screen. The setting itself is kept, so when the folder is available again, it is used from the next start.
- The setting is stored in `~/Library/Application Support/OrbiTUS/settings.json` on macOS and in `%LOCALAPPDATA%\OrbiTUS\settings.json` on Windows. The Windows uninstaller deletes this settings file but not the results folder.
- If the results folder is given by the start option `--workspace` (or the environment variable `ORBITUS_WORKSPACE`), that folder takes precedence and cannot be changed in "Settings".

| File | Content |
|---|---|
| `<name>-finish.xyz` | Structure after geometry optimization (named as in the course scripts). Saved automatically. |
| `MO_005_HOMO.cube` and others | Cube file of a wavefunction, when you click "Save cube file". It can also be opened with VESTA. |
| `DOS_<name>.csv` | Density of states (total and decomposed), COOP / COHP of the chosen pair, when you click "Save CSV". |
| `<name>-scan.csv` | Result of a bond-length scan (bond length and total energy), when you click "Save CSV". |
| `<name>-DOS.png`, `<name>-scan.png` and others | Figures on the screen, when you click "Save figure". |
| XYZ animation of a vibration, HTML of the MO diagram, JSON of the results | When you click the corresponding save button. |
| `<name>-IR.csv`, `<name>-Raman.csv`, `<name>-thermo.csv` | Sticks and curves of IR and Raman, and tables and temperature dependence of the thermochemistry, when you click "Save CSV" in each view. |
| `<name>-excited.csv`, `<name>-uvvis.csv`, `EXC_S1_particle.cube` and others | Table of the excited states, UV-vis spectrum, cube files of the natural transition orbitals (hole, electron) and the difference density. |
| `<name>-scan-s1.xyz`, `<name>-IRC.csv`, `<name>-IRC.xyz` | Structures of a scan (XYZ with the frames one after another), numbers and structures of the IRC. |
| `<name>-CASSCF_6_6.csv` (`CASCI_…` for CASCI) | CASSCF energies, occupation numbers of the natural orbitals, configurations. |
| `<name>-orbital_path.csv`, `<name>-orbital_path.xyz` | Orbital energies of a Walsh / correlation diagram, and the structures of the path. |
| `<name>-fragdiagram.csv`, `<name>-ligandfield.csv` | Levels and compositions of an interaction diagram, d-orbital splitting and Δ. |
| Files of crystals | See the section "Crystals". |

## What is calculated

| Item | Description |
|---|---|
| SCF | RHF / UHF / ROHF and RKS / UKS / ROKS of PySCF. The method "Automatic" is restricted for spin 0 and unrestricted otherwise. If the SCF does not converge, it is repeated once with a level shift and then once with the Newton method. If it still does not converge, "not converged" is shown. |
| Electron correlation | MP2, CCSD, CCSD(T) (`pyscf.mp`, `pyscf.cc`). The reference is Hartree–Fock and all electrons are correlated (no frozen core, as in the course scripts). For open shells the reference is UHF (if ROHF is selected, the ROHF orbitals are used). The energy-level diagram, the wavefunctions and the density of states are those of the HF reference orbitals. Geometry optimization is done on the HF surface, and the correlation energy is calculated at the final structure. Vibrational analysis is available only for HF and DFT. |
| Basis sets | 24 basis sets: STO-3G, 3-21G, the 6-31G and 6-311G families, cc-pVXZ, aug-cc-pVXZ and the def2 family (the same as in pyscf-cli). The default is STO-3G. |
| Functionals | LDA (Slater exchange + VWN correlation), PBE, PBE0, B3LYP, BLYP, BP86, M06, M06-2X, ωB97X. The default is B3LYP. ωB97X-D does not work in this version of PySCF, so it cannot be selected. ωB97X with D3(BJ) becomes ωB97X-D3(BJ) (see "Notation and definitions"). |
| Geometry optimization | geomeTRIC (`pyscf.geomopt.geometric_solver`), with the default convergence criteria of geomeTRIC. |
| Vibrational analysis | Analytical Hessian (`mf.Hessian().kernel()`) and `pyscf.hessian.thermo.harmonic_analysis`. 3N−6 normal modes (3N−5 for linear molecules) without translation and rotation. Imaginary vibrations are shown in red as negative frequencies. The zero-point energy is ½Σhν̃ over the real vibrations. IR intensities come from the atomic polar tensors, obtained from the solutions of the response equations (CPHF) that are solved for the Hessian (no extra calculation). Raman activities come from 19 SCF and gradient calculations in electric fields. Thermochemical quantities are calculated in OrbiTUS with the formulas for a rigid rotor, harmonic oscillator and ideal gas, and the rotational symmetry number σ is determined from the point group on the screen. |
| Wavefunctions | The molecular orbital is calculated on a grid with a margin of at least 3.0 Bohr and at most 20 Bohr around the atoms (the margin follows the extent of the orbital, so that the absolute value of ψ on the walls of the grid is smaller than 0.005, the smallest isosurface value), and the isosurface is drawn. Positive is yellow and negative is blue (as in VESTA). |
| Density of states | Each molecular orbital is broadened with a Gaussian function (width σ, default 0.3 eV) and the results are added. The decomposition is a Löwdin or Mulliken projection, with weights for each element and angular momentum (s, p, d, f) (the same weights as in `calc_pyscf_dos.py` of the course). |
| Bond analysis | COOP (overlap population density) and COHP for each pair of elements. Bonding means COOP > 0 and COHP < 0. The graph shows COOP and −COHP, and the sums over the occupied orbitals, ICOOP and ICOHP, are given. For the definitions see "Definitions of COOP and COHP" below. |
| Scan | Repeats the calculation at equally spaced values (3–101 points). "Rigid" moves only the smaller side of the chosen coordinate as a rigid body; "Relaxed" does a constrained optimization with geomeTRIC at each point. For diatomic molecules, a polynomial through the 5 points around the lowest one gives estimates of the equilibrium bond length r_e, the force constant k and the harmonic frequency ν̃ = (1/2πc)√(k/μ). For accurate values use ② Geometry optimization and ③ Vibrational analysis. |
| Symmetry | CrystOD determines the point group, and the structure is turned to the standard orientation (principal axis along z) and symmetrized. The irreducible representations of the molecular orbitals and normal modes are determined from their characters, and the IR / Raman activity from the selection rules. |
| Excited states | `tdscf` of PySCF (HF: CIS / TDHF, DFT: TDA / TDDFT). Small calculations diagonalize the full response matrix; large ones solve for more roots than needed with the Davidson method and check them. The irreducible representations of the states are determined from the characters of the transition densities. |
| Solvent | IEF-PCM of PySCF (`mf.PCM()`). ε and the refractive index n are from the solvent table of PySCF (Minnesota Solvent Descriptor Database). Excited states are nonequilibrium (n² instead of ε). |
| Dispersion correction | D3(BJ) (two-body terms), implemented in OrbiTUS with NumPy and connected to the dispersion interface of PySCF. It enters the energy, the gradient and the Hessian. The reference data are in `src/orbitus/data/d3/` (see "License and acknowledgments"). |
| Transition state, IRC | Transition-state optimization and IRC of geomeTRIC 1.1.1. The verdict is based on the number of imaginary frequencies (absolute value 20 cm⁻¹ or more) in the final vibrational analysis. |
| CASSCF | CASSCF / CASCI of `pyscf.mcscf`. The molecular orbitals saved in ① are used as they are, and the chosen orbitals form the active space. State averaging is over 2–4 states. |
| Walsh / correlation diagram | SCF at each point of the path. The orbitals of neighboring points are matched by their overlap in Löwdin-orthogonalized atomic orbitals that move with the atoms, using the Hungarian method. The tolerance for determining the point group is 0.01 Å. |
| Ligand field, interaction diagram | SCF for each fragment with only the basis functions of its own atoms (one atom: spherical average). The composition of the molecular orbitals is calculated exactly with W = X ∘ (C_Fᵀ S C_F X), X = C_F⁻¹ C. The d shares are Löwdin projections. |
| Crystals | Periodic systems of PySCF (KRKS), GTH pseudopotentials, density fitting with FFT. The k-point path is from seekpath, the space group from spglib, and the irreducible representations are assembled from parts of CrystOD. See the section "Crystals". |

## Notation and definitions

### Labels of irreducible representations (molecules)

- The choice of axes for the labels follows CrystOD. For ethylene, a planar D2h molecule, for example, the HOMO is 1b₂u and not 1b₃u as in the usual Mulliken convention. This is so that the energy-level diagram and the MO diagram show the same labels.
- Linear molecules (C∞v, D∞h) are labeled with σ, π, δ and g / u, and atoms with 1s, 2p, 3d and so on.
- For point groups that have no character table in CrystOD, such as D4d (the S₈ molecule), the labels and activities of orbitals and vibrations are not shown. The calculation itself works.
- The automatic determination (pymatgen) sometimes returns a point-group name that does not match the number of symmetry operations (for example, it calls an S₆ complex Th). The app counts the symmetry operations again and shows a point group whose name and order agree. An explanation then appears in the "Structure" tab. The sample [Co(NH₃)₆]³⁺ is shown as S₆ and the sample [Fe(H₂O)₆]²⁺ as Th (order 24), both with labels.
- The features added in 0.3.0 (selection rules of vibrations, excited states, natural orbitals of CASSCF, Walsh diagrams, fragment orbitals) all use the same choice of axes and the same labels. Orbitals are in lower case (1b₁); states and Γ_vib are in upper case (¹B₁, 2A₁ + B₂).

### B₁ and B₂ in benzene and similar molecules

With the axes of CrystOD, the names B₁ and B₂ may be interchanged with respect to many textbooks in molecules such as benzene that have two sets of twofold axes of the same kind. In benzene, the lowest ππ* singlet is shown as ¹B₁u instead of ¹B₂u, and B₂g and B₁g are also interchanged in Γ_vib of the vibrations. This has been so since 0.2.3 and has not been changed in 0.3.0. When you compare with a textbook, pay attention to the different choice of axes.

### Labels of irreducible representations (crystals)

- The irreducible representations of crystal bands are shown in the notation of CrystOD (the same convention as the Bilbao Crystallographic Server), with GM5+ as Γ₅⁺, X1 as X₁ and so on. They are not the names of older textbooks (such as Γ₂₅′). There is no conversion table in the app, because it could not be fully verified.
- The names of the k points follow the names of the irreducible representations (the standard setting of the space group). When they differ from the names of seekpath (triclinic and some orthorhombic crystals), the text below the band diagram says how they were interchanged.
- At points that lie on a symmetry line, such as U and K of the face-centered cubic lattice, the irreducible representations of that line (Σ₁ and so on) are shown.

### Definitions of COOP and COHP (molecules)

For a pair of elements A and B, the contribution of molecular orbital i is defined as follows (μ is a basis function on an atom of A and ν on an atom of B; pairs of an atom with itself are excluded; both directions, A–B and B–A, are counted).

- COOP_i = Σ C_μi S_μν C_νi (S is the overlap matrix)
- COHP_i = Σ C_μi F_μν C_νi (F is the Fock matrix, in eV)

For each orbital, the on-atom terms plus the COOP of all pairs add up to 1, and the corresponding sum for COHP is the orbital energy ε_i. The energy origin is that of the molecular orbital energies themselves (vacuum level at 0).
The course script `calc_pyscf_dos.py` counts only one direction, and for COHP it uses the one-electron Hamiltonian (h_core) instead of the Fock matrix. The COOP of this app is therefore exactly twice that of the course script, and the COHP values are different (the meaning of the sign is the same). This definition has not been changed in 0.3.0.

### Definitions of COOP and COHP (crystals)

- Pairs of atoms are counted as for molecules (both directions). F(k) and S(k) in the Bloch representation are transformed back to real space by an inverse Fourier transform, which gives the matrices for each pair of atoms.
- The orbital energies of a crystal have no common reference such as the vacuum level. COHP is therefore calculated with H′ = F − E_ref S. E_ref is the valence-band maximum for insulators and the Fermi level (calculated with the k points of ③) for metals. The 0 eV of the band diagram and of the density of states is the same E_ref.
- ICOHP depends on the choice of E_ref, but COOP and ICOOP do not. The check of the sum rule (sum of ICOHP = sum of the energies of the occupied bands) uses the values of F without subtracting E_ref.
- COOP and COHP are shown only for the minimal basis (GTH-SZV). The bonding analysis needs a minimal basis that is close to atomic orbitals; in a basis with polarization functions (GTH-DZVP), the way the electrons are divided among pairs of atoms loses its meaning. For one nearest-neighbor C–C bond of diamond (4×4×4 k points, density of states 8×8×8, 80 Ha), GTH-SZV gives −ICOHP 12.6 eV and ICOOP 0.83, but GTH-DZVP gives −ICOHP −33.6 eV and ICOOP −4.05, which looks antibonding. For other basis sets the button "Run the SCF again with GTH-SZV" appears. For crystals with elements that automatically use a large basis set (such as Mg), COOP and COHP cannot be shown.

### ωB97X and D3(BJ)

If you choose the dispersion correction D3(BJ) with ωB97X, the functional itself is replaced by ωB97X-D3(BJ) (ωB97X-V without the VV10 term), as PySCF does. The "Method" line also shows ωB97X-D3(BJ). The difference in total energy from ωB97X without the correction (−0.94 eV for H₂O with def2-SVP) is therefore not the dispersion energy. The dispersion energy is the separately shown E_disp.

### LDA

"LDA" for molecules and "LDA" for crystals are both Slater exchange with VWN correlation (`lda,vwn` in PySCF). If only the string `'lda'` is given to PySCF, the calculation contains exchange only (no correlation) and the values differ (the band gap of Si with GTH-DZVP is 0.544 eV with exchange and correlation and 0.431 eV with exchange only).

## Summary of the verification

For each feature of 0.3.0, someone other than its author recalculated the results of the app with an independent method and compared them. The numbers in the table are the largest differences found. They are not comparisons with experiment (the purpose is to check that the calculations are implemented correctly). All calculations were done on the CPU in double precision (float64).

| Feature | Compared with | Result |
|---|---|---|
| IR intensity | Central differences of the dipole moment of field-free SCF calculations with respect to the atomic coordinates (5 molecules, including UHF / UKS, ECP and solvent) | Relative difference of the intensity at most 3.1×10⁻⁴, difference of the frequency at most 0.01 cm⁻¹ |
| Raman activity | Differences of finite-field polarizabilities at structures displaced along independently calculated normal modes | Relative difference at most 1.8×10⁻⁴ (3.2×10⁻³ only for the π vibration of HCN, 10⁻⁴ in absolute value). Difference of the depolarization ratio at most 1.1×10⁻⁵ |
| Thermochemistry | `thermo` of PySCF (with the same rotational symmetry number σ) | At most 7×10⁻⁸. PySCF's own σ for benzene is 4, which is wrong; the app uses 12 from the point group |
| Selection rules of vibrations | Activities obtained directly from the symmetry operations (7 molecules) | 0 mismatches |
| Excitation energies and oscillator strengths | Direct PySCF calculations (20 systems) | Energy difference at most 1.3×10⁻⁵ eV, difference of f at most 1.7×10⁻⁶ |
| Missing excited states | Exact diagonalization of the response matrix (14 cases) | 0 missing states, energy difference at most 8.4×10⁻⁵ eV |
| Irreducible representations of excited states | PySCF calculations with symmetry (Abelian groups) | All 62 states agree |
| Solvent (IEF-PCM) | Calculations with the PCM of PySCF set up directly | Difference of the total energy at most 1.5×10⁻⁸ Ha, of frequencies in a solvent at most 0.005 cm⁻¹, of excitation energies in a solvent at most 6.5×10⁻⁶ eV |
| Dispersion correction D3(BJ) | The `dftd3` library 1.7.0 (38 structures, 7 parameter sets) | Energy difference at most 3.2×10⁻¹³ Eh, gradient difference at most 5.2×10⁻¹³ Eh/Bohr |
| Frequencies with D3(BJ) | Finite differences of the total energy of Ar₂ (HF) | Difference 0.02–0.04 cm⁻¹ |
| Scan | Separate SCF calculations at the same structures, separately set up constrained optimizations | Rigid at most 10⁻⁹ Ha, relaxed at most 1.5×10⁻⁶ Ha |
| Transition states | Finite-difference Hessian (10 cases) | Difference of the imaginary frequency at most 0.4 cm⁻¹ |
| IRC | Minima obtained by separate geometry optimizations from both ends | Energy difference at most 5.7×10⁻⁷ Ha, RMSD of the structures at most 9.7×10⁻⁴ Å. The barrier of the NH₃ inversion is 46.6139 and 46.6144 kJ/mol |
| Transition states and IRC with solvent or D3(BJ) | Separately set up calculations (6 cases) | Difference of the barrier within 0.03 kJ/mol |
| CASSCF | CASSCF of PySCF set up again with the chosen orbitals (8 cases) | Energy difference at most 3.5×10⁻⁹ Ha in 7 cases (in the remaining case the orbital optimization converged to a different minimum). Difference of the configuration weights at most 1.3×10⁻⁶ (5.2×10⁻⁵ only for H₂CO) |
| Walsh / correlation diagram | Separate calculations of each point with symmetry (20 paths) | No wrongly connected lines (except cases found in the verification and then corrected). Difference of the total energy at most 3.4×10⁻¹¹ Ha, of the orbital energies at most 6.3×10⁻⁶ Ha. All 266 end labels agree |
| Composition in fragment orbitals | Sum rules, and calculations set up with a different metric | Deviation of the sum of the composition from 1: 10⁻¹⁴; difference of the total for each fragment at most 2×10⁻⁶ |
| Ligand-field splitting Δ | Separately set up Löwdin projections (12 complexes) | Difference at most 2×10⁻⁵ eV (8×10⁻³ eV only for gas-phase [MnF₆]⁴⁻ with UKS, which fell into a different SCF solution) |
| Total energies and bands of crystals | Direct PySCF calculations (11 cases) | Difference of the total energy at most 5×10⁻¹¹ Ha (graphene 4.7×10⁻⁸ Ha), of the bands at most 1.7×10⁻⁴ eV (the digits shown) |
| Irreducible representations of crystals | Characters calculated directly on a grid (diamond, NaCl, GaAs, Si) | All agree |
| COOP / COHP of crystals | Direct sums in real space | Difference of the nearest-neighbor ICOOP 10⁻¹¹; sum of ICOOP = number of electrons (10⁻¹⁰); sum of ICOHP = sum of the energies of the occupied bands |
| Fermi level and density of states of metals | Fermi level and density of states calculated independently with the same k points | Difference of the Fermi level 10⁻¹³ eV. Difference between the density of states summed up to 0 eV and the number of electrons within 0.02 (Al, Li, Na, Cu, Al₃Li) |
| Automatic cutoff | Calculations with a cutoff of 300 Ha | Within 0.2 mHa per atom and 1 meV for the gap in the 12 samples (MgO before the pseudopotential of Mg was changed to GTH-q2). Within 0.023 mHa per atom for SiC, BN, AlP, TiC, ZnO |
| Density of states of metals | Fermi level calculated again separately (Al, Li, Na, Cu, Al₃Li) | Difference of the Fermi level about 10⁻¹³ eV, integral up to 0 eV within ±0.02 of the number of electrons |

The limits found in the verification are given in the next section, "Limitations".

## Limitations

### General

- The available theories are HF, DFT, MP2, CCSD and CCSD(T). With MP2, CCSD and CCSD(T), vibrational analysis, transition-state search, IRC and relaxed scans are not possible. Geometry optimization is done on the HF surface (the structure does not include correlation).
- The cost of CCSD and CCSD(T) grows with the 6th to 7th power of the number of basis functions. Use them for small molecules with small basis sets.
- Vibrational analysis is not possible with ROHF / ROKS (there is no analytical Hessian). Excited states cannot be calculated either.
- The MO diagram (④) is available only for restricted calculations (RHF / RKS; ROHF / ROKS for open shells). For an open-shell molecule, set the method to "Restricted", because "Automatic" means unrestricted there. It is calculated in the gas phase without a solvent.
- For the samples [Co(NH₃)₆]³⁺ and [Fe(H₂O)₆]²⁺, ④ MO diagram cannot be drawn, because the point-group determination inside the drawing library (CrystOD) returns a point-group name that does not match the number of symmetry operations. See the diagram of ① Calculate energy levels for the labeled orbital energies.
- The step that counts the symmetry operations again when the name and the number do not match was added in 0.3.0. Version 0.2.3 used the same point-group determination (pymatgen, through CrystOD). The two samples for which the mismatch occurs were added in 0.3.0.
- The point-group determination (pymatgen) compares x, y and z separately with the tolerance. A symmetry operation can therefore be accepted even if the atoms it should bring together are up to about 1.7 times the tolerance apart. For some distorted molecules, the point group found is lower than the highest one the structure would allow.
- For a distorted molecule, the point group can be right and the labels of the irreducible representations can still be missing. Another tolerance may help.
- The result card of a geometry optimization has no line for the method, and it is not marked as an "old result" when you change the settings (as in 0.2.3).
- When a bond is stretched far, the curve of a restricted calculation (such as RHF) does not reach the correct dissociation limit. There can also be points at which the SCF or CCSD does not converge (these points are drawn hollow and are not used for the fit).
- The estimated calculation times are rough.
- The PySCF for macOS distributed on PyPI runs with 1 thread. For benzene with B3LYP/6-31G*, the SCF takes about 2 seconds and the vibrational analysis about 90 seconds (Mac Studio M3 Ultra). A confirmation dialog appears before a heavy calculation.
- On macOS, the number of threads for the matrix operations of numpy and scipy (OpenBLAS) is limited to 4 (without the limit, threads spin idly in calculations with small matrices and slow them down). You can change it with the environment variable `OPENBLAS_NUM_THREADS`.
- On macOS, 0.3.0 has been run only on macOS 15.6 (one Mac Studio with M3 Ultra), not on macOS 12.3 to 14. It has not yet been run on Windows. The last version confirmed on a Windows 11 PC is 0.2.4 (see "Windows support").
- On Windows, the numbers of threads are limited to `OPENBLAS_NUM_THREADS=4` and `OMP_NUM_THREADS=2` (from 0.2.4). In addition, the number of PySCF threads is decided for each calculation from the virtual memory that is free at that time (at most 4). The reason is that PySCF 2.15.0 tries to allocate about 3.2 GB of memory per thread in gradient calculations such as geometry optimization, and Windows needs that much free virtual memory. The chosen number of threads is shown in the "Log" tab. If you set the environment variable `OMP_NUM_THREADS` before starting the app, that value is used as it is (for a nested value such as `4,2`, the first number). An empty value, or a value that is not a positive integer, is treated as not set. The memory limit of PySCF (max_memory) is decided from what remains after subtracting 3.3 GB per thread from the available memory (the smaller of the free physical memory and the free virtual memory). The speed on Windows has not been measured.

<!-- EN-CHECK: state of 0.3.0 on Windows -->

### Vibrations and thermochemistry

- The harmonic approximation is used. Anharmonicity is not included.
- In vibrational analysis with DFT, the grid for the integration of the exchange-correlation energy is left at the default of PySCF (level 3). Frequencies below 100 cm⁻¹ are sensitive to this grid: the stretching vibration of Ar₂ (B3LYP-D3(BJ)/def2-SVP) comes out as 49 cm⁻¹, but as 64 cm⁻¹ with a fine grid (level 9). When there is such a vibration, a note appears on the screen. Vibrations above 100 cm⁻¹ changed by no more than 0.4 cm⁻¹ when the grid was changed.
- The electronic entropy in the thermochemistry is only R ln(2S+1); orbital degeneracy is not included. If there is a vibration below 50 cm⁻¹, the vibrational entropy may come out too large.
- With a solvent, the Raman activity cannot be calculated yet. Raman activities with DFT and UHF have not been compared with an independent method.

### Weakly bound dimers

- To find a distance between molecules, as in Ar₂, draw the curve with ⑤ Scan (bond length, with the other coordinates "Relaxed") and look at the lowest point, rather than using geometry optimization. The energy surface is so flat that the geometry optimization of Ar₂ with B3LYP (without D3(BJ)), started from 3.9 Å, stopped as "converged" at 3.899 Å, although the lowest point of the energy curve was near 3.55 Å.
- In a relaxed scan of the water dimer, the point at 2.6 Å did not converge.

### Excited states

- For open shells (UHF / UKS), when the symmetry of the ground state cannot be determined reliably (non-Abelian groups and others), the state symbols and the selection rules are not shown.
- MP2 / CCSD in a solvent uses the solvent polarization of HF unchanged. This is shown in the notes of "Energy levels".
- When the ground-state SCF solution is unstable, calculations without TDA (TDHF / TDDFT) are refused. Use TDA.
- EOM-CCSD and spin–orbit coupling are not available.

### Transition states and IRC

- Transition-state structures are not symmetrized (only the point group is determined).
- The handling that marks one side of an IRC as "Incomplete" has never been triggered with a real input and has not been verified.
- Two-dimensional scans and path searches such as NEB are not available.

### CASSCF

- CASSCF can start only from HF orbitals (RHF / ROHF). It cannot be used with a solvent.
- A symmetry-broken solution with an even lower energy may exist (confirmed for CH₄).
- With the keyboard, the list of crowded levels can only be closed with Esc.

### Walsh / correlation diagram

- The way of connecting lines by following all orbitals (the last correction) was checked by its author in 28 or more cases with the verification procedure, but has not yet been checked again by the person in charge of the verification.
- For structures in which a degenerate set is only partly filled, the SCF solution breaks the symmetry, and orbitals with the same label do not have equal energies (▲ in the diagram).

### Ligand field and interaction diagram

- Δ is a difference of orbital energies and is not the same as the Δ obtained from an absorption spectrum. For open-shell complexes calculated with UHF / UKS, neither the α nor the β value is the Δ of ligand-field theory.
- The point group of the sample [Co(NH₃)₆]³⁺ is S₆ because of the directions of the NH₃ hydrogens (it is not Th). t2g splits into ag + eg, and eg becomes eg, but the splitting is very small (much smaller than 0.1 eV). The point group of the sample [Fe(H₂O)₆]²⁺ is Th, and its d orbitals split into eg + tg.
- For an open-shell complex, when for either α or β no set of d levels fits the number of d electrons, neither Δ is shown (the reason is given in a warning).

### Crystals

The limits for crystals are at the end of the section "Crystals".

## If the calculation process ends abnormally

Calculations run in a process separate from the app. When this process ends without returning a result, the following happens (from 0.2.4).

1. The same calculation is repeated automatically, once only, in "safe mode". In safe mode, matrix operations run with 1 thread and the memory limit of PySCF is lowered.
2. If the calculation process of the repeated run works to the end (it gives a result, or stops with an ordinary error caused by the settings, for example), all later calculations also run in safe mode until you close the app (this is shown at the bottom right of the window and in the log). They may be slower.
3. If the repeated run also ends abnormally, an error is shown. The exit code and its meaning, the state of the memory, and the last text printed by the calculation process appear in the "Log" tab.

If Windows shows the message that PySCF could not allocate its working memory (about 3.2 GB of virtual memory per thread), close other applications or free some space on the system drive (C:). When the drive has little free space, Windows cannot enlarge the virtual memory (page file). If little virtual memory is free when a calculation starts, a warning appears in the "Log" tab.

The text printed by the calculation process can be recorded only after the process has begun to prepare the calculation. If the process stops while it is still starting, only the exit code is recorded.

To report the problem to your teacher, send one of the following.

- The text you get with "Copy log" in the "Log" tab, pasted into an e-mail or similar.
- The log file `orbitus.log`. On Windows it is in `%LOCALAPPDATA%\OrbiTUS\logs` (type this into the address bar of File Explorer to open the folder), on macOS in `~/Library/Logs/OrbiTUS`. One line (time, version, process number) is written each time the app starts, and a report is written when a calculation process ends abnormally. When the file exceeds 2 MB, the older content is moved to `orbitus.log.old` (in the Windows version, only when the app starts).

## For developers

### Structure

The calculation engine (Python) and the user interface (HTML / JavaScript) are connected by HTTP within this computer only (127.0.0.1). The window is made with pywebview, which uses WKWebView on macOS and WebView2 on Windows.

```
src/orbitus/
  __main__.py   start (window / browser / server only / self-test)
  server.py     HTTP server (standard library only). The API is described in docs/API.md
  session.py    loaded structures and results
  settings.py   reads and writes the settings file (results folder)
  jobs.py       runs calculations in a separate process (one at a time, can be canceled; diagnosis of abnormal ends and safe mode)
  sysinfo.py    state of the memory, choice of the number of threads and the memory limit, meaning of exit codes, app log
  jobkinds.py   registration of the kinds of calculation (from 0.3.0; section 10.0 of docs/API.md)
  registry.py   registration of exports, additional APIs and structure loaders
  i18n.py       language of the texts made in Python (English / Japanese)
  features/     registration of each feature (core, vibspec, environment, dispersion, excited, reaction, casscf, orbdiagram, ligandfield, crystal)
  winsupport.py checks at start on Windows only (WebView2 Runtime and others)
  engine/       calculation engine (can also be imported and used without the server)
    xyzio.py      reads and writes XYZ / SDF, bond lengths and bond angles
    options.py    lists of basis sets and functionals, list of sample molecules, estimated times
    symmetry.py   point groups, symmetrization, irreducible representations, IR / Raman activity (uses CrystOD)
    calc.py       SCF, electron correlation, geometry optimization, vibrational analysis, bond-length scan (PySCF, geomeTRIC)
    dos.py        weights for the density of states, COOP / COHP
    orbitals.py   cube data of wavefunctions
    modiagram.py  MO diagram of CrystOD
    vibspec.py, thermo.py           IR intensity, Raman activity, thermochemistry
    excited.py, excited_solver.py   excited states
    environment.py                  solvent (IEF-PCM)
    d3/                             dispersion correction D3(BJ)
    geomove.py, reaction.py         scan, transition states, IRC
    casscf.py                       CASSCF
    orbpath.py, sympath.py          Walsh / correlation diagram
    fragments.py, ligandfield.py    interaction diagram, ligand-field splitting
    crystal_*.py                    crystals (structure, SCF and bands, density of states and COOP / COHP, crystal orbitals, irreducible representations, from molecules to crystals)
  web/          user interface (HTML / CSS / JavaScript without a build step, 3Dmol.js included). The files of each feature are in web/js/features/
  data/examples/ sample molecules (157 XYZ files)
  data/crystals/ sample crystals (CIF and POSCAR, 12 files)
  data/d3/      reference data of D3(BJ), with their sources (NOTICE) and license
packaging/      files for making the distributed packages (PyInstaller, disk image, Windows installer)
  make_icon.py          builds icon.icns and icon.ico from icon.png
.github/workflows/  tests and build of the Windows version (GitHub Actions)
tests/          pytest
```

### Environment

```bash
uv venv --python 3.12 .venv
```

```bash
uv pip install --python .venv/bin/python -e ".[dev]"
```

- PySCF is fixed to 2.15.0. It is the first version distributed with a wheel for Windows, and it also has a wheel for macOS (Apple silicon) (2.15.1 has no wheel for macOS arm64).
- CrystOD 0.5.x from PyPI is used. `engine/symmetry.py` uses some internal functions of CrystOD, so the version is limited to below 0.6.
- Crystal calculations use pymatgen, spglib, seekpath and phonopy. They are installed together with CrystOD (they are not listed directly in `pyproject.toml`).
- No additional package is needed for the dispersion correction (D3(BJ) is implemented in OrbiTUS).

### Tests

```bash
.venv/bin/python -m pytest -q
```

The tests check the point groups, the labels of molecular orbitals, the irreducible representations and selection rules of vibrations, geometry optimization, the normalization of cube data, correlation energies, the sum rules of the density of states, scans and the HTTP API with H2O, NH3, CH4, C6H6, CO2, O2 and others. They also include tests of the features of 0.3.0 (IR, Raman and thermochemistry, excited states, solvent, D3(BJ), transition states and IRC, CASSCF, Walsh diagram, ligand field, crystals) and tests that check parts of the user interface with node (1212 tests; on 2026-12-23 all of them passed on macOS 15.6, in about 10 to 11 minutes on a Mac Studio with M3 Ultra). Tests of the processing for Windows and the thread settings, and of the handling of an abnormally ended calculation process and safe mode, are also included.

The tests that compare with the course material run only when the environment variable `ORBITUS_LECTURE_DIR` gives the folder of the course material (or when its location is written on line 1 of `tests/.lecture_dir`).

### Self-test

In a real window, the app performs a series of operations by itself (load → ① → show an orbital → ② → ③ → play a vibration → ④ → MP2 → density of states → ⑤ → change of the results folder and so on: 15 steps from 0.2.3 and 17 steps for the features of 0.3.0 (IR, Raman and thermochemistry, excited states, D3(BJ), scan, transition state, IRC, CASSCF, Walsh diagram, interaction diagram, and for crystals loading, SCF, bands, crystal orbital, density of states, from molecules to crystals); 32 steps in total), writes the results and images of the window to a folder, and quits. Use it to check that the app works on a new OS or on Windows.

```bash
.venv/bin/python -m orbitus --self-test ~/Desktop/orbitus-selftest --lang en
```

The packaged app works in the same way.

```bash
dist/OrbiTUS.app/Contents/MacOS/OrbiTUS --self-test ~/Desktop/orbitus-selftest --lang en
```

`--lang en` runs the self-test in English, and `--lang ja` in Japanese. In English, a step also fails when Japanese characters are visible in the window.

With 0.3.0, all 32 steps passed on macOS 15.6 (Mac Studio with M3 Ultra, 2026-12-23): from source in Japanese (74 seconds) and in English (72 seconds), and in the packaged apps (standard edition 72.0 seconds, English edition 69.5 seconds). In all four runs, the total energy of H₂O with HF/STO-3G is −2039.847777 eV. Started without `--lang` and without a settings file, the standard edition comes up in Japanese and the English edition in English.

The self-test has passed if `ok` in `report.json` is `true`. The exit code is 0 for a pass, 1 for a failure and 2 for a timeout.
The self-test uses only `settings.json` and the folder `workspace` inside the folder you give. It does not touch your usual settings file or results folder.

## Windows support

The same code is written to run on Windows as well. For 0.2.4, the following was checked on the Windows machine of GitHub Actions (windows-latest, x64). 0.3.0 has not yet been run on Windows; the first run of "Build Windows" (GitHub Actions) with 0.3.0 follows this commit.

- `pytest` passes completely (only the comparison with the course material is not run, because the material is not there).
- The self-test (15 steps) of `OrbiTUS.exe` packaged with PyInstaller passes in a folder whose name contains Japanese characters and spaces.
- The memory used by the calculation process of a geometry optimization was measured with different numbers of threads. Even when the calculation process ends abnormally because of too little memory, the calculation finishes in the repeated run in safe mode.
- When the memory that one process can allocate is limited to 6000 MiB, the calculation process of the geometry optimization ends abnormally during the self-test, but the repeated run in safe mode finishes and the self-test passes to the end.
- The version installed with the installer also passes the self-test and can be uninstalled.
- Installing over an existing version keeps the setting of the results folder. Uninstalling deletes the settings, and the folder with the results stays.
- When the OrbiTUS installer is run with QuantumChem-TUS 0.2.0 installed, the old version is removed and replaced by OrbiTUS.

The numbers of the self-test (total energy of H2O, correlation energy of MP2, frequencies, scan of H2) agree with the macOS version to the digits shown.
0.2.4 was also checked on a student's Windows 11 PC. The self-test passed, and the geometry optimization and vibrational analysis of methane and benzene finished. The app has not yet been run on Windows 10. 0.3.0 has not yet been run on any Windows PC.
The English mode and the English edition have so far been run on macOS only, and not on Windows.

<!-- EN-CHECK: state of 0.3.0, of the English mode and of the English edition on Windows; self-test steps on Windows (15) -->

On Windows, the following points differ from macOS.

- The app and the calculation processes run in the UTF-8 mode of Python (CrystOD would otherwise fail to write the HTML of the MO diagram with the default character encoding of Japanese Windows).
- At start, the app checks for the WebView2 Runtime and .NET Framework 4.7.2 or later, and shows instructions if they are missing.
- The size of the window is adjusted to the screen (for example 1366 × 768).
- The log is written to `%LOCALAPPDATA%\OrbiTUS\logs`.
- When a calculation process ends abnormally, the report is written to the same `orbitus.log` (see "If the calculation process ends abnormally").
- PySCF 2.15.0 has a wheel for Windows (win_amd64), so WSL is not needed.

## Building the files for distribution

### macOS (.dmg)

```bash
packaging/build_macos.sh
```

```bash
packaging/build_dmg.sh
```

The first command makes `dist/OrbiTUS.app` (249 MB), and the second makes `dist/OrbiTUS-<version>-macOS-arm64.dmg` (about 92 MB) and a file with its SHA-256. For 0.3.0 on a Mac Studio with M3 Ultra, the first command took 107 seconds for the standard edition and 108 seconds for the English edition, and the second took 56 and 52 seconds. The sizes are about the same for both editions.

For the English edition, set `ORBITUS_EDITION=en` for both commands.

```bash
ORBITUS_EDITION=en packaging/build_macos.sh
```

```bash
ORBITUS_EDITION=en packaging/build_dmg.sh
```

This makes `dist/OrbiTUS-<version>-en-macOS-arm64.dmg`. The app is called `dist/OrbiTUS.app` in both editions, and building one replaces the other, so make the `.dmg` of one edition before you build the other. `build_dmg.sh` stops with an error if the edition of the app is not the one you asked for.

`build_macos.sh` checks, for every executable file in the packaged app, the macOS version it needs (12.3 or lower) and that it is arm64, and fails if one does not match.
In 0.3.0, seekpath and the periodic-system modules of PySCF, which the crystal calculations use, the D3(BJ) data (`data/d3/`) and the sample crystals (`data/crystals/`) are also packaged. The self-test, which includes crystal calculations, passes in the packaged apps of both editions on macOS (see "Self-test").
If numpy, scipy and orjson are installed without further options, you get wheels for new macOS versions only, so they are replaced by wheels that also run on older macOS versions before the build.

```bash
MACOSX_DEPLOYMENT_TARGET=12.0 uv pip install --python .venv/bin/python --python-platform aarch64-apple-darwin --only-binary :all: --reinstall-package numpy --reinstall-package scipy --reinstall-package orjson "numpy==2.5.5" "scipy==1.18.1" "orjson==3.13.0"
```

### Windows (.exe)

On a Windows PC (x64), install Python 3.12 and Inno Setup 6.3 or later, and run the following.

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -SelfTest
```

This makes the installer (`OrbiTUS-<version>-Windows-x64-Setup.exe`), the zip file and a list of SHA-256 values (`SHA256SUMS-Windows-x64.txt`) in `dist\`. The versions of the packages are fixed in `packaging/requirements-windows.txt` (the same versions as those checked on macOS).

For the English edition, add `-Edition en` (or set the environment variable `ORBITUS_EDITION=en`).

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -Edition en -SelfTest
```

This builds the standard app folder first and makes the English edition from a copy of it. If `dist\OrbiTUS` has already been built, `-Edition en -ReuseApp` uses it as it is. The installer (`OrbiTUS-<version>-en-Windows-x64-Setup.exe`), the zip file and the list of SHA-256 values (`SHA256SUMS-Windows-x64-en.txt`) are made in `dist\en\`.

Even without a Windows PC, you can run "Build Windows" (`.github/workflows/build-windows.yml`) of GitHub Actions manually. It runs the tests, the build, the self-test and the check of the installation, and puts the files in Artifacts. It builds both editions (`OrbiTUS-Windows-x64` and `OrbiTUS-Windows-x64-en` in Artifacts). It has not yet been run with 0.3.0 or with the English edition; the first run follows this commit.

<!-- EN-CHECK: the workflow has not yet built the English edition on GitHub; update after the first run -->

### Signatures

Neither file has a signature that proves who developed it (macOS: ad-hoc signature only, not notarized; Windows: no code signature). This is why the steps described in "Download and installation" are needed the first time you open the app.
To remove these warnings, macOS needs signing with a Developer ID of the Apple Developer Program and notarization, and Windows needs a code-signing certificate.

## License and acknowledgments

MIT License ([LICENSE](LICENSE)). OrbiTUS uses the following software.

- [PySCF](https://pyscf.org/) (Apache-2.0)
- [geomeTRIC](https://github.com/leeping/geomeTRIC) (BSD-3-Clause)
- [CrystOD](https://pypi.org/project/CrystOD/) (MIT)
- [3Dmol.js](https://3dmol.csb.pitt.edu/) (BSD-3-Clause, included in `src/orbitus/web/vendor/`)
- [pywebview](https://pywebview.flowrl.com/) (BSD-3-Clause)
- Crystals: [pymatgen](https://pymatgen.org/) (MIT), [spglib](https://spglib.readthedocs.io/) (BSD-3-Clause), [seekpath](https://github.com/giovannipizzi/seekpath) (MIT), [phonopy](https://phonopy.github.io/phonopy/) (BSD-3-Clause). All of these are installed together with CrystOD.

### About the D3(BJ) data

The code for the dispersion correction D3(BJ) was written for OrbiTUS from the equations in the papers of Grimme et al. (S. Grimme, J. Antony, S. Ehrlich, H. Krieg, J. Chem. Phys. 132, 154104 (2010); S. Grimme, S. Ehrlich, L. Goerigk, J. Comput. Chem. 32, 1456 (2011)). The numerical tables (C6 reference values, coordination numbers of the reference systems, ⟨r⁴⟩/⟨r²⟩, covalent radii) were read from the data files of the following packages and collected in `src/orbitus/data/d3/d3bj_reference.npz`.

- [tad-dftd3](https://pypi.org/project/tad-dftd3/) 0.7.0 (Apache-2.0)
- [tad-mctc](https://pypi.org/project/tad-mctc/) 0.11.3 (Apache-2.0)

The damping parameters (s6, s8, a1, a2) were taken from the parameter table (`parameters.toml`) of the Python package `dftd3` 1.7.0. The values are the same as in the corresponding table of tad-dftd3 0.7.0. The code of `dftd3` (LGPL) and tad-dftd3 is not included. Details of the sources are in [`src/orbitus/data/d3/NOTICE`](src/orbitus/data/d3/NOTICE), and the text of the license is in [`src/orbitus/data/d3/LICENSE-Apache-2.0`](src/orbitus/data/d3/LICENSE-Apache-2.0). Elements from H to Rn (Z ≤ 86) are used.

---

# 日本語

[English](#orbitus) | 日本語

PySCF と CrystOD を，コマンドラインを使わずに操作するための教育用アプリケーションです．
東京理科大学 先進工学部 マテリアル創成工学科の講義「マテリアル計算科学」で，
[pyscf-cli](https://github.com/ahntaeyoung1212/pyscf-cli) と授業用スクリプト `calc_pyscf*.py` の代わりに使うことを想定しています．

XYZ ファイルを読み込み，分子を 3D で見ながら，次の計算をボタン操作だけで行えます．
0.3.0 からは，CIF や POSCAR を読み込んで結晶のバンド構造と状態密度も計算できます．

アプリの表示は，日本語と英語の 2 つの言語に対応しています (「日本語版と英語版」を参照)．

## 機能の一覧

左のパネルの「計算」の節に ①〜⑤，折りたたみの「発展」の節に ⑥〜⑪ があります．

| 操作 | 内容 |
|---|---|
| ① エネルギー準位を計算 | 分子軌道のエネルギー準位図を描く．準位をクリックすると波動関数 (等値面) を表示する． |
| ② 構造緩和 | エネルギーが最も低い構造を探す．途中の構造の変化とエネルギーの推移を表示する． |
| ③ 振動解析 | 調和近似で振動数と振動準位を求める．0.3.0 から IR 強度，ラマン活性 (追加の計算)，熱化学量，群論による選択律も出る．準位をクリックすると分子が振動する． |
| ④ 分子軌道ダイアグラム | フラグメントの軌道から分子軌道ができる様子を CrystOD で描く． |
| ⑤ 走査 | 結合長，結合角，二面角のどれか 1 つを変えて全エネルギーの曲線を描く (0.2.3 までは 2 原子分子の結合長だけ)．「固定」と「緩和」を選べる． |
| ⑥ 励起状態 (発展) | CIS / TDHF / TDA / TDDFT で励起エネルギーと振動子強度を求め，UV-vis スペクトルを描く．状態の既約表現と選択則を表示する． |
| ⑦ 遷移状態の探索 (発展) | 作業中の構造から鞍点を探し，振動解析で虚数振動数が 1 つかを確かめる． |
| ⑧ 反応経路（IRC） (発展) | 遷移状態から両側の谷へ経路をたどり，障壁と反応エネルギーを求める． |
| ⑨ CASSCF（活性空間を選ぶ） (発展) | エネルギー準位図の上で活性空間を選び，CASSCF / CASCI を計算する．自然軌道の占有数と主な電子配置を表示する． |
| ⑩ ウォルシュ図・相関図 (発展) | 構造を連続的に変えたときの軌道エネルギーを線でつなぎ，既約表現で色分けする． |
| ⑪ 配位子場と相互作用図 (発展) | 錯体の d 軌道の分裂 Δ と，2 つのフラグメントの軌道から分子軌道ができる相互作用図を描く． |
| 溶媒 (詳細設定) | 連続誘電体モデル IEF-PCM で溶媒の効果を入れる (16 種類)． |
| 分散力補正 (詳細設定) | Grimme の D3(BJ) 補正を入れる． |
| 結晶: ① 結晶の SCF 計算，② バンド構造，③ 状態密度（DOS） | CIF / POSCAR やサンプル結晶を読み込むと，左のパネルが結晶用になる．バンドに既約表現を付け，部分状態密度と COOP / COHP を描く． |

① を実行すると，状態密度 (DOS) と結合の解析 (COOP / COHP) も「状態密度」タブに表示されます．
分子軌道と基準振動には，点群の既約表現 (1a₁，1t₂，σg，πu など) と IR / Raman 活性が自動で付きます．
新しい機能の使い方は「新しい機能 (0.3.0)」，数値の約束ごとは「表記と定義の約束」，計算結果をどう確かめたかは「検証のまとめ」にあります．

## ダウンロードとインストール

配布用のファイルは [Releases](https://github.com/ahntaeyoung1212/orbitus/releases) にあります．

| OS | ファイル | 動作環境 |
|---|---|---|
| macOS | `OrbiTUS-0.3.0-macOS-arm64.dmg` | Apple シリコン (M1 以降) の Mac，macOS 12.3 (Monterey) 以降 |
| Windows | `OrbiTUS-0.3.0-Windows-x64-Setup.exe` | Windows 10 (バージョン 1809 以降) または Windows 11，64 ビット (x64) |

Python や PySCF を別に入れる必要はありません．計算結果は，最初はホームフォルダの中の `OrbiTUS` フォルダに保存されます (保存先はアプリの「設定」で変えられます．「結果の保存先」を参照)．

### 日本語版と英語版

同じアプリに 2 つの版があります．標準版は日本語で，英語版 (ファイル名に `-en-` が付くもの) は英語で起動します．どちらの版にも両方の言語が入っていて，言語はいつでも切り替えられます．このほかに違うのは，`.dmg` の中の説明のファイルと，Windows のインストーラーの言語だけです．

- 言語を変えるには，「設定」を開き，「言語 / Language」で日本語と English を切り替えます．画面が読み込み直されますが，構造と結果は残ります．選んだ言語は保存され，どちらの版を入れていても，次の起動から使われます．
- 計算が結果の中に書いた文章は，もう一度計算するまで，その計算をしたときの言語のまま残ります．
- 英語版のファイルは `OrbiTUS-0.3.0-en-macOS-arm64.dmg`，`OrbiTUS-0.3.0-en-Windows-x64-Setup.exe`，`OrbiTUS-0.3.0-en-Windows-x64.zip` です．下の手順は標準版のファイル名で書いてあります．英語版の手順も同じです．
- 2 つの版を並べてインストールすることはできません．一方を入れると，もう一方と置き換わります．設定のフォルダは共通なので，設定は残ります．
- 英語の表示と英語版は，これまで macOS だけ (macOS 15.6) で動かしていて，Windows ではまだ動かしていません．

<!-- EN-CHECK: English mode / English edition: update "on macOS only" once it has run on Windows -->

### macOS

1. `.dmg` を開き，OrbiTUS を Applications フォルダへドラッグします．
2. 初めて起動するときだけ，次の操作が必要です．このアプリは Apple の公証 (notarization) を受けていないので，ダブルクリックしただけでは警告が出て開きません．
   - macOS 15 (Sequoia) 以降: 警告を閉じ，システム設定 → プライバシーとセキュリティ を開き，セキュリティの項目にある「このまま開く」を押します．
   - macOS 12〜14: control キーを押しながらアプリをクリックし，メニューの「開く」を選びます．

同じ説明が，ディスクイメージの中の「はじめにお読みください.txt」にもあります．Intel の Mac では動きません．
英語版のディスクイメージでは，このファイルは英語の「Read me first.txt」です．

### Windows

1. `OrbiTUS-0.3.0-Windows-x64-Setup.exe` をダブルクリックします．管理者の権限は要りません (自分のユーザーのフォルダにインストールされます)．
2. インストーラーにコード署名がないので，Windows の保護の画面 (SmartScreen) が出ます．「詳細情報」を押し，ファイル名を確かめてから「実行」を押します．
3. スタートメニューの OrbiTUS から起動します．

- 画面の表示には「Microsoft Edge WebView2 ランタイム」を使います．Windows 11 には初めから入っています．Windows 10 で「見つからない」という案内が出たときは，案内に従って Microsoft のページからインストールしてください．
- インストーラーを実行できない PC では，`OrbiTUS-0.3.0-Windows-x64.zip` を使えます．zip を右クリックしてプロパティを開き，「許可する」にチェックを入れてから展開し，中の `OrbiTUS.exe` を実行します．
- アンインストールは，設定 → アプリ から行います．保存先の設定 (`%LOCALAPPDATA%\OrbiTUS\settings.json`) は消えますが，計算結果のフォルダは残ります．新しい版を上書きでインストールしたときは，設定も残ります．

### QuantumChem-TUS を使っていた人へ

このアプリは，0.2.0 までは QuantumChem-TUS という名前でした．0.2.1 から OrbiTUS に変わりました．

- macOS: アプリケーションフォルダの古い `QuantumChem-TUS.app` は自動では消えないので，手でゴミ箱へ移動してください．計算結果の保存先は `~/OrbiTUS` に変わりました．これまでの `~/QuantumChem-TUS` フォルダはそのまま残り，アプリが動かしたり消したりすることはありません．
- Windows: OrbiTUS のインストーラーが，インストールされている QuantumChem-TUS を自動で削除してから OrbiTUS を入れます．計算結果のフォルダ (`%USERPROFILE%\QuantumChem-TUS`) はそのまま残ります．新しい結果は `%USERPROFILE%\OrbiTUS` に保存されます．

### ダウンロードしたファイルの確認

Releases のページに，各ファイルの SHA-256 を載せています．手元のファイルの値は次のコマンドで求められます．

```bash
shasum -a 256 OrbiTUS-0.3.0-macOS-arm64.dmg
```

```powershell
Get-FileHash OrbiTUS-0.3.0-Windows-x64-Setup.exe
```

## ソースから動かす

```bash
.venv/bin/python -m orbitus
```

| オプション | 意味 |
|---|---|
| (なし) | アプリのウィンドウを開く． |
| `--lang ja` / `--lang en` | この起動のあいだの表示の言語を決める (日本語 / 英語)． |
| `--browser` | ウィンドウの代わりに既定のブラウザで開く． |
| `--no-window --port 8941` | 画面を開かずにサーバーだけ動かす (開発・テスト用)． |
| `--workspace フォルダ` | この起動のあいだだけ結果の保存先を決める (画面の「設定」では変えられなくなる)． |
| `--settings ファイル` | 設定ファイルの場所を変える (開発・テスト用)． |
| `--self-test フォルダ` | 自己診断を行う (後述)． |

表示の言語は，次の順に調べて，最初に見つかったものに決まります: オプション `--lang`，環境変数 `ORBITUS_LANG` (`ORBITUS_LANG=en` または `ORBITUS_LANG=ja`)，「設定」で選んだ言語，版の既定の言語，日本語．ソースには版の指定がないので，どれも指定しなければ日本語で起動します．英語で起動するには，次のようにします．

```bash
.venv/bin/python -m orbitus --lang en
```

## 使い方

1. 「ファイルを開く」で XYZ ファイル (または PubChem の SDF / MOL ファイル) を選ぶ．ウィンドウにドロップしてもよい．「サンプル分子」には 157 種類 (分子 145，原子 12) と，「結晶」のグループに結晶 12 種類が入っている (後述)．CIF と POSCAR を開くと結晶用の画面になる (「結晶」の節)．
2. 左の「計算設定」で理論 (平均場: HF / DFT，電子相関: MP2 / CCSD / CCSD(T))，基底関数，電荷，スピン 2S を選ぶ．スピンは授業のスクリプトと同じく 2S = Nα − Nβ (不対電子の数) で指定する．溶媒と分散力補正は「詳細設定」の中にある．
3. 「計算」の ①〜⑤ のボタンを押す．⑥〜⑪ は，その下の折りたたみの「発展」を開くと出る．計算中は経過と「中止」ボタンが表示される．
4. 右の「エネルギー準位」「状態密度」「振動準位」「走査」「構造」「ログ」のタブで結果を見る．⑥〜⑪ の結果は，結果があるときだけ現れる 2 段目のタブ (「励起状態」「反応経路」「CASSCF」「軌道の相関」「配位子場」) に出る．準位をクリックすると，中央の 3D 表示に波動関数や振動が出る．
5. 右上の「結果フォルダを開く」で保存したファイルのフォルダを開き，「設定」で結果の保存先を変える．

「状態密度」タブでは，分解のしかた (軌道別，元素別，元素 × 軌道)，射影の方法 (Löwdin / Mulliken)，ガウス関数の幅 σ，エネルギーの原点 (絶対値 / HOMO を 0) を選べます．「結合の解析」で元素の組 (C–H など) を選ぶと，COOP と −COHP の曲線が出ます．
「走査」タブでは，曲線の点をクリックするとその構造が 3D で表示されます．2 原子分子の結合長の走査では，最低点のまわりの当てはめから平衡結合長，力の定数，調和振動数の目安が出ます．曲線は 8 本まで重ねられます．

表示する単位は授業に合わせてあります．エネルギーは eV を先に，Hartree を併記します (1 Hartree = 27.211386245988 eV)．長さは Å，振動数は cm⁻¹ です．障壁や熱化学量は kJ/mol でも示します．

### 点群と対称化

分子を読み込むと，アプリは点群を判定し，「詳細設定」の「構造を対称化する」がオンなら，その対称性を厳密にもつように原子の位置を直します．その下の「許容誤差 (Å)」は，点群を判定するときの許容誤差です (最初は 0.1 Å)．値を変えて「構造に適用」を押すと，構造を読み込み直します (結果は消えます)．

- 欄には，画面に出ている構造に実際に使った許容誤差が出ます．たとえば「⑦ 遷移状態の探索」の結果は，あえて 0.01 Å で判定するので，0.01 と出ます．自分で設定した値は残っていて，次の構造にはその値を使います．
- 少しゆがんだ分子では，選んだ許容誤差で見つかった対称操作が 1 つの点群にならないことがあります．そのときは，点群になるまで許容誤差を半分ずつ下げます (0.001 Å まで)．それでも決まらなければ，対称性のない構造 (C₁) として扱います．使った許容誤差は，「構造」タブと「ログ」タブの注意に書きます．対称化は，こうして決めた点群に対してだけ行います．

### サンプル分子

ヘッダーの「サンプル分子 ▾」を押すと，二原子分子，三原子分子，水素化物，ハロゲン化物と超原子価分子，酸化物・オキソ酸・単体，炭化水素，芳香族と複素環，官能基をもつ有機分子，生体に関わる分子，遷移金属錯体，分子間相互作用 (二量体)，反応と遷移状態，形を変えた構造 (相関図の相手)，原子の 14 のグループに分けた一覧が開きます．一番下に結晶のグループ「結晶」があります (「結晶」の節)．上の欄に日本語の名前，化学式，英語名のどれかを入れると絞り込めます (例: 「ベンゼン」「C6H6」「benzene」．大文字と小文字，全角と半角，ひらがなとカタカナは区別しません)．Enter で最初に見つかった分子を読み込み，Esc で閉じます．最初の画面には基本的な 12 種類と「すべてのサンプル分子 (157 種類) を見る」のボタンが出ます．三重項の O₂，B₂，S₂ ではスピン 2S = 2 が自動で入ります．イオンのサンプルでは電荷が，[Fe(H₂O)₆]²⁺ ではスピン 2S = 4 (高スピン) も自動で入ります．

構造の出どころ: 多くの分子は PubChem の 3D 配座を点群に合わせて対称化したもの (一部はさらに HF/def2-SVP で構造緩和したもの) で，各ファイルの 2 行目に PubChem の CID が書いてあります．一部の無機分子 (PF₅，SF₄ など) は理想化した構造です．新しく加えた二原子分子は実験の平衡結合長，BeH₂，XeF₂，BH₃，B₂H₆ は結合長と結合角を与えて組み立てた構造です (値は各ファイルの 2 行目)．0.2.2 までの 31 種類は変えていません．なお PySCF 2.15 の STO-3G には Xe のデータがないので，XeF₂ と XeF₄ は def2-SVP などの基底で計算します．

0.3.0 で加えた 20 種類は，どれも手で組み立てた構造で，構造緩和していません (値は各ファイルの 2 行目)．

- 遷移金属錯体 (7 種類): [TiF₆]²⁻，Cr(CO)₆，Ni(CO)₄，[PtCl₄]²⁻，[Ni(CN)₄]²⁻，[Co(NH₃)₆]³⁺，[Fe(H₂O)₆]²⁺．⑪ 配位子場の例です．[PtCl₄]²⁻ は def2 基底で計算します．
- 分子間相互作用 (二量体，4 種類): Ar₂，メタン二量体，水二量体，ベンゼン二量体 (T 字形)．結合の弱い二量体は，構造緩和ではなく ⑤ 走査で分子間の距離を変えて極小を探してください (「制限」の節)．
- 反応と遷移状態 (4 種類): HCN ⇄ HNC，平面アンモニア，重なり形エタン，SN2 反応 Cl⁻ + CH₃Cl の遷移状態の初期構造．⑦ 遷移状態の探索の例です．
- 形を変えた構造 (4 種類): 平面正方形のメタン，直線形の水，軸方向に伸ばした SF₆，90° ねじれたエチレン．⑩ 相関図の相手です (原子の並びが元のサンプルと同じです)．
- 炭化水素のグループに，メチルラジカル CH₃ (2S = 1) を加えました．

## 新しい機能 (0.3.0)

③ 振動解析に加わったもの，⑥ 励起状態，「詳細設定」の溶媒と分散力補正，⑤ 走査と ⑦ ⑧，⑨，⑩，⑪ の順に説明し，結晶の機能は「結晶」の節にまとめます．各節は，何がわかるか (使い方)，数値の意味，できないこと・注意の順です．

### 振動スペクトル（IR・ラマン）と熱化学

「③ 振動解析」の結果を，タブ「振動準位」の上にある切り替え **準位 | IR | ラマン | 熱化学** で見られます．「準位」はこれまでと同じ振動準位の図です．

#### IR スペクトル

振動で分子の双極子モーメントが変わると，その振動数の赤外光が吸収されます．③ 振動解析をすると，追加の計算なしで各振動の IR 強度（km/mol）も求まります．

1. 「③ 振動解析」を実行します（構造緩和のあとがおすすめです）．
2. 「振動準位」タブで「IR」を選びます．
3. 棒の高さが IR 強度，曲線は棒に幅（ローレンツ関数）をつけて重ねたものです．横軸は波数で，左が大きい値です（実験のスペクトルと同じ向き）．
4. 「線幅」のスライダーで曲線の幅（半値全幅 4〜60 cm⁻¹）を変えられます．
5. 「振動数の補正係数」を入れると，振動数にその係数をかけて表示します（IR とラマンで共通の値です．CSV にも画面と同じ値が使われます）．HF の振動数は電子相関を無視していることと非調和性のため実験より 1 割ほど高く出るので，HF なら 0.9 程度，B3LYP なら 0.96 程度をかけると実験と比べやすくなります（目安です）．
6. 棒をクリックすると，その振動が 3D で動きます．下の表の行をクリックしても同じです．
7. 「図を保存」で PNG，「CSV を保存」で棒の値と曲線の数値を保存できます．

縮退した振動（E や T，直線分子の Π）は 1 本の棒にまとめ，強度は足し合わせて表示します．表の ν̃ は波数（cm⁻¹），IR は IR 強度（km/mol），ラマンはラマン活性（Å⁴/amu）です．CSV の `mode` 列は 1 から数えます（ν1 が 1）．

DFT で 100 cm⁻¹ より低い振動数があるときは，注意を表示します．低い振動数は，交換相関エネルギーの数値積分に使う格子に敏感だからです．たとえば Ar₂（B3LYP-D3(BJ)/def2-SVP）の伸縮振動は，OrbiTUS の格子では 49 cm⁻¹，十分細かい格子では 64 cm⁻¹ になります（同じ格子でもエネルギーの差から求めると 64 cm⁻¹）．100 cm⁻¹ より高い振動は，確かめた範囲では，格子を変えても 0.4 cm⁻¹ 以下しか変わりませんでした（H₂O₂ のねじれ振動（321 cm⁻¹）では 0.1 cm⁻¹ 程度）．

#### ラマンスペクトル

振動で分極率（電子雲の変形しやすさ）が変わると，ラマン散乱が起きます．ラマン活性は追加の計算が必要です．

1. 「③ 振動解析」のあと，「ラマン」を選び，「ラマン活性を計算」を押します（かかる時間の見積もりがボタンの横に出ます）．
2. 分子に弱い電場をかけて SCF とエネルギー勾配を 19 回計算し，分極率が振動でどれだけ変わるかからラマン活性（Å⁴/amu）を求めます．③ と同じ設定で計算するので，設定を変えたときは ③ からやり直してください．
3. 表の ρ は偏光解消度です．全対称振動では 0.75 より小さく，それ以外の振動ではちょうど 0.75 になります．
4. 平均分極率（Å³）も表示します．

溶媒を「なし」以外にしているときは，ラマン活性はまだ計算できません．

#### 群論による選択律

IR とラマンの画面の下に，点群，Γ_vib と，現れる既約表現ごとの活性を示します．

- IR 活性: その既約表現に x，y，z のどれかが属する（表では「活性（z）」のように成分を示します）．
- ラマン活性: その既約表現に x²，xy などの 2 次の関数が属する．
- 対称中心のある分子（CO₂，ベンゼンなど）では，IR 活性な振動はラマン不活性，ラマン活性な振動は IR 不活性です（交互禁制律）．
- 構造が点群の対称性を厳密にもつとき（「詳細設定」の「構造を対称化する」がオン），群論で禁制の振動は，計算した強度も 0 になります．表の数値で確かめてください（「群論」の列で線を引いた IR，R）．
- 対称化をオフにして読み込んだ構造は，点群に近くても厳密には対称でないことがあります．そのときは禁制のはずの振動にも小さな強度が出ます．画面はその振動に * をつけ，最大の値と，その小さな強度が構造のずれから来ることを示します．既約表現を決められない振動（「群論」の列が –）が出ることもあります．

軸の向きは OrbiTUS の標準の向き（「構造」タブの座標）です．ベンゼンの B₁ と B₂ のように，教科書と名前が入れかわる場合があります．

#### 熱化学

理想気体・剛体回転子・調和振動子の近似で，温度 T と圧力 P での熱力学量を求めます．

1. 「③ 振動解析」のあと，「熱化学」を選びます．
2. 温度（K）と圧力（atm）を入れると，すぐに表とグラフが更新されます（初期値 298.15 K，1 atm）．温度は 1〜5000 K，圧力は 0.000001〜10000 atm の範囲で入力します．範囲の外の値を入れると入力欄の下にそう表示し，表とグラフは前の値のまま残します．表の上に，どの T と P の値かを示します．
3. 表の見方:
   - 電子エネルギー E_el: 原子核が静止しているときのエネルギー（SCF のエネルギー）．
   - ゼロ点エネルギー ZPE: 0 K でも残る振動のエネルギー．E₀ = E_el + ZPE が 0 K でのエネルギーです．
   - 熱補正（並進・回転・振動）: 温度 T で分子が動くことによる内部エネルギー U の増え方．
   - エンタルピー H = U + RT，ギブズエネルギー G = H − TS．
   - 上の表は全エネルギー（eV と Hartree），下の表は E_el からの差（kJ/mol）です．
   - エントロピー S（並進・回転・振動・電子）．回転のエントロピーには回転対称数 σ（画面に出ている点群から決まります．例: H₂O は C₂v なので σ = 2）が入ります．
   - 電子のエントロピーは R ln(2S+1)（S はスピン量子数）です．軌道の縮退（例: ²Π の OH）は入れていません．
4. グラフは 50〜1000 K での H(T) − H(0)，−T·S(T)，G(T) − E₀ です（kJ/mol）．縦の線が選んだ温度です．
5. 「CSV を保存」で表とグラフの数値を保存できます．

注意:

- 虚数振動数があるとき（エネルギー極小でない構造）は，その振動を除いて計算し，警告を出します．先に構造緩和をしてください．
- 50 cm⁻¹ より低い振動があると，調和振動子近似ではその振動のエントロピーが大きく出すぎることがあります．
- 原子 1 個のときは，「① エネルギー準位を計算」のあとに，並進と電子の寄与だけを表示します．
- σ は画面に出ている点群で決めます．対称化をオフにして読み込んだ構造でも，点群が D₆h と判定されれば σ = 12 を使います．
- 反応のエネルギー変化 ΔG などは，同じ方法・基底で計算した分子どうしの G の差で求めます．

### 励起状態と吸収スペクトル（UV-vis）

**何がわかるか**

分子が紫外線や可視光を吸収すると，電子が占有軌道から空軌道へ移った「励起状態」になります．「励起状態」の計算では，基底状態の SCF のあと，励起状態のエネルギー E（eV）と波長 λ = 1239.84 / E（nm），吸収の強さを表す振動子強度 f を，低い方から指定した数だけ求めます．

- **CIS / TDHF**（HF のとき）と **TDA / TDDFT**（DFT のとき）が使えます．TDA（タム–ダンコフ近似）は「電子が上がる」向きの成分だけを使う近似で，HF では CIS と同じものです．TDA を使わないと「戻る」向きの成分も入った TDHF / TDDFT（線形応答）になります．
- **吸収スペクトル**：縦線は振動子強度 f に比例する高さで，曲線はそれぞれの状態をガウス関数で広げて足したモル吸光係数 ε（L mol⁻¹ cm⁻¹）です．ε を波数で積分すると f = 4.32 × 10⁻⁹ ∫ε dν̃ になるように広げています．幅 σ（eV）はスライダーで変えられます．実際のスペクトルの幅は分子の振動や溶媒から来るもので，計算から決まる量ではありません．
- **状態の記号**：たとえば 1 ¹B₁ は「¹B₁ の対称性をもつ一重項のうち，いちばん低いもの」です．基底状態と同じ全対称の既約表現（A₁ など）は，基底状態を 1 番と数えて 2 番から数えます．縮退した状態（E や Π など）は 1 組にまとめて表示します．
- **選択則**：基底状態が全対称のとき，光を吸収できる（許容）のは，x，y，z と同じ既約表現をもつ励起状態だけです．それ以外は「禁制（対称性）」で，計算でも f = 0 になります．一重項の基底状態から三重項への遷移は「禁制（スピン）」です．
- **主な電子配置**：その励起状態がどの軌道からどの軌道への電子の移動でできているかと，その割合（%）です．たとえば「HOMO (1b₁) → LUMO (4a₁) 87 %」です．
- **遷移軌道（NTO）**：「正孔」は電子が抜ける軌道，「電子」は電子が入る軌道です．いくつもの電子配置が混ざった状態でも，この 1 組でほとんど表せることが多く，重み（%）が 100 % に近いほどよく表せています．「差電子密度」は，励起状態と基底状態の電子密度の差です．

**使い方**

1. 分子を読み込み，理論（HF または DFT）と基底関数を選びます．
2. 左の「発展」を開き，「⑥ 励起状態」を押します．
3. 開いた画面で状態の数（1–30，ふつうは 10），一重項・三重項，TDA を使うかを選びます．画面の下に，実際に使う方法（例：TDDFT（B3LYP））と見積もり時間が表示されます．
4. 「計算する」を押します．終わると「励起状態」タブが開きます．
5. スペクトルの縦線か，表の行をクリックすると，その状態の遷移図（どの軌道からどの軌道へ，矢印の太さが割合）と「正孔」「電子」「差電子密度」のボタンが出ます．ボタンを押すと 3D 表示に等値面が出ます．
6. 「CSV を保存」で状態の表やスペクトルを，「図を保存」でスペクトルの図を，結果フォルダに保存できます．

**数値の意味**

- E はエネルギー差（垂直励起エネルギー）です．基底状態の構造のまま電子だけが変わったときの値で，吸収スペクトルの極大の位置に対応します．
- f は 0 から 1 くらいの数で，大きいほど強く吸収します．f が 0.1 を超える状態は強い吸収帯になります．
- 対称性で禁制な状態でも，実際の分子では振動によって弱く見えることがあります（計算はしません）．
- ベンゼンでは，いちばん強い吸収 ¹E₁u のほかに，f = 0 の ¹B₂u，¹B₁u がその下にあります．このアプリの座標の取り方（CrystOD の規約）では，B₁u と B₂u の名前が教科書と入れ替わることがあります．

**できないこと・注意**

- 制限開殻（ROHF / ROKS）では計算できません．開殻分子は「自動」か「非制限」で計算してください．非制限法では一重項・三重項を選べず，スピンの混ざった状態が出ることがあります．開殻分子で基底状態の対称性を確実に決められないときは，状態の記号と選択則を表示しません．
- MP2，CCSD，CCSD(T) を選んでいても，励起状態は HF を基準にした CIS / TDHF で計算します．
- 表示される N 個の励起状態は，いつも下から N 個です（小さな計算では行列をそのまま対角化し，大きな計算では根を多めに求めて確かめます）．確かめられないときは注意が出ます．
- 原子では状態の既約表現（点群の記号）はつけません．
- 基底状態の SCF の解が不安定なとき（例：三重項の O<sub>2</sub>，UHF/STO-3G）は，TDA を使わない計算（TDHF / TDDFT）では励起状態を求められず，「基底状態の SCF 解が不安定なため，TDA を使わない計算（TDHF / TDDFT）では励起状態を求められませんでした．「TDA（タム–ダンコフ近似）を使う」にチェックを入れて計算し直してください．」と表示されます．TDA を使うと計算できます．
- 状態の数を大きくすると，計算時間が長くなります．ベンゼン（B3LYP/def2-SVP）の 10 状態で，TDA は数十秒，TDDFT はその 2 倍くらいです．

### 溶媒（IEF-PCM）

**何がわかるか**

溶液の中の分子は，まわりの溶媒分子の電荷の偏り（分極）によって安定化されます．「溶媒」を設定すると，分子のまわりの空洞の外側を誘電率 ε の連続した誘電体とみなす **IEF-PCM**（分極連続体モデル）で計算します．分子の電子分布が溶媒を分極させ，その分極が作る電場が分子の電子分布をまた変える，というつり合いを SCF の中で解きます．

- 溶媒は 16 種類から選べます（水，メタノール，エタノール，アセトニトリル，DMSO，DMF，アセトン，ジクロロメタン，THF，クロロホルム，ジエチルエーテル，トルエン，ベンゼン，四塩化炭素，シクロヘキサン，ヘキサン）．ε と屈折率 n は PySCF の溶媒の表（Minnesota Solvent Descriptor Database）の値です．
- 計算の「方法」の行に「水中」などと表示されます．ログには溶媒和エネルギー（静電的な部分）が eV と kJ/mol で表示されます．

**使い方**

1. 「詳細設定」を開き，「溶媒」で溶媒を選びます．選んだ溶媒の ε が横に表示されます．
2. エネルギー準位，構造緩和，振動解析，励起状態などをいつもどおり実行します．どの計算にも溶媒が入ります．
3. 気相（溶媒なし）に戻すには「なし（気相）」を選びます．

**数値の意味**

- 全エネルギーは溶媒中のもので，気相より低くなります．差のおもな部分が静電的な溶媒和エネルギー E<sub>solv</sub> です．水中の H₂O で数十 kJ/mol，イオンでは数百 kJ/mol になります．
- 空洞の形成や分散力などの静電的でない寄与は入っていません．実験の溶媒和自由エネルギーと直接は比べられません．
- 励起状態では，吸収は一瞬で起こるので，溶媒の電子だけが追いつく「非平衡」の扱いになります（誘電率に ε ではなく n² を使います）．

**できないこと・注意**

- 分子軌道ダイアグラム（CrystOD）は溶媒を入れずに気相で計算します．
- 溶媒を入れると，計算時間が少し長くなります．
- 溶媒中の MP2 / CCSD は，HF のときの溶媒の分極をそのまま使います．

### 分散力補正 D3(BJ)

**何がわかるか**

分散力（ロンドン力）は，電子の分布がたえず揺らぐことで生じる弱い引力です．希ガスどうし，メタンどうし，ベンゼンの重なりのように，分子と分子を引きつけ合う力のかなりの部分をしめます．HF 法は電子相関を含まないので，この力をまったく表せません．B3LYP や PBE などのふつうの汎関数も，離れた電子どうしの相関を表せないので，ほとんど含みません．D3(BJ) は，原子と原子の距離だけから計算する補正エネルギー

E<sub>disp</sub> = −Σ<sub>A&lt;B</sub> [ s<sub>6</sub> C<sub>6</sub> / (r<sup>6</sup> + f<sup>6</sup>) + s<sub>8</sub> C<sub>8</sub> / (r<sup>8</sup> + f<sup>8</sup>) ]

を全エネルギーに足して，これを補います．C<sub>6</sub>，C<sub>8</sub> は原子の組ごとの係数（まわりに結合している原子の数で少し変わります），f = a<sub>1</sub>√(C<sub>8</sub>/C<sub>6</sub>) + a<sub>2</sub> は近距離で補正が大きくなりすぎないようにする「減衰」の距離，s<sub>6</sub>，s<sub>8</sub>，a<sub>1</sub>，a<sub>2</sub> は汎関数ごとに決められたパラメータです（Grimme ら，2010 年と 2011 年の論文）．

**使い方**

1. 分子を読み込みます．分子間の力を見るなら，二量体（2 分子を並べた構造）を読み込みます．
2. 「理論」で HF か DFT を選びます．DFT では D3(BJ) のパラメータがある汎関数（PBE，PBE0，B3LYP，BLYP，BP86，ωB97X）を選びます．
3. 「詳細設定」を開き，「分散力補正」を「D3(BJ)」にします．
4. ① エネルギー準位，② 構造緩和，③ 振動解析，⑤ 走査などをいつもどおり実行します．どの計算にも補正が入ります．
5. 「エネルギー準位」の「方法」の行に「D3(BJ)」と表示されます．設定欄の下に，直前の計算の補正エネルギー E<sub>disp</sub> が eV，Hartree，kJ/mol で表示されます．

**数値の意味**

- 表示される全エネルギーには E<sub>disp</sub> が含まれています．補正のない値は「全エネルギー − E<sub>disp</sub>」です．
- E<sub>disp</sub> はいつも負（引力）です．1 つの分子の中の原子どうしにも働くので，単独の分子でも 0 にはなりません．
- 分子間の相互作用エネルギーは「二量体のエネルギー − それぞれの分子のエネルギー」で求めます．HF や B3LYP では弱すぎる（あるいは反発になってしまう）分子間の引力が，D3(BJ) を使うときちんと現れます．
- 補正は電子の分布を変えないので，同じ構造なら軌道のエネルギーや形，双極子モーメントは補正なしと同じです（ωB97X は例外です．汎関数そのものが変わるので，軌道も変わります．下の注意を見てください）．変わるのはエネルギー，力（構造緩和の結果），振動数とそれにともなう振動の形です．

**できないこと・注意**

- MP2，CCSD，CCSD(T) では使えません．これらの電子相関にはもともと分散力が含まれているからです．
- SVWN（LDA），M06，M06-2X には D3(BJ) のパラメータがないので使えません．
- ωB97X で D3(BJ) を選ぶと，汎関数そのものが変わります．D3(BJ) と組で作られた ωB97X-D3(BJ)（ωB97X-V から VV10 を除いたもの）で計算し，「方法」の行にも「ωB97X-D3(BJ)」と表示されます．このため，補正なしの ωB97X との全エネルギーの差は水で約 1 eV にもなり，分散力補正エネルギーではありません．分散力補正エネルギーは別に表示される E<sub>disp</sub>（水で約 −0.016 eV）です．全エネルギーは同じ設定の計算どうしで比べてください．
- 3 体の項（3 つの原子の間の補正）は含めていません．元素は H から Rn までです．
- 基底関数が小さいと，基底関数重ね合わせ誤差（BSSE）のために分子間の引力が大きめに出ます．定量的な比較には def2-TZVP 程度の基底関数を使ってください．
- 二量体の分子間の距離は，構造緩和よりも ⑤ 走査で曲線を描いて確かめてください（「制限」の「弱く結合した二量体」）．

### 座標の走査・遷移状態・反応経路（IRC）

**何がわかるか**

化学反応は，原子の並びがエネルギーの「谷」（反応物）から「峠」（遷移状態）を越えて別の「谷」（生成物）へ移ることです．OrbiTUS 0.3.0 では，次の 3 つの計算でこの山と谷を調べられます．

- **走査**：結合長・結合角・二面角のどれか 1 つを等間隔に変えて，それぞれの全エネルギーを計算し，曲線にします．エタンの C–C 軸まわりの回転（二面角）では，ねじれ形が谷，重なり形が山になり，その差が回転の障壁です．
  - **固定**：ほかの結合長や角度はそのままで，選んだ座標だけを変えます．速いですが，ほかの座標がゆるまないので，山は実際より高めに出ます．
  - **緩和**：各点で選んだ座標だけを固定し，ほかの座標を構造緩和します．時間はかかりますが，実際の反応の道すじに近い曲線になります．
- **遷移状態の探索**：作業構造から出発して，エネルギーの峠（1 つの方向にだけ山の頂上で，ほかの方向には谷になっている点）を探します．見つかった構造は必ず振動数を計算して確かめます．虚数振動数がちょうど 1 つなら「遷移状態」，0 なら「極小」（谷に落ちた），2 つ以上なら「高次の鞍点」と表示します．
- **反応経路（IRC，固有反応座標）**：遷移状態から両側の谷へ，最も急な下り道をたどります．横軸の反応座標 s は，質量で重みをつけた原子の移動距離（amu^1/2 Bohr）です．両端の構造と，遷移状態との差（障壁の高さ），両端の差（反応エネルギー）がわかります．

**使い方**

1. 分子を読み込み，理論（HF または DFT）と基底関数を選びます．
2. **走査**：左の「⑤ 走査」を押します．開いた画面で「結合長」「結合角」「二面角」のどれかを選び，原子をリストから選びます（3D 表示で先に原子を順にクリックしておくと，その原子が選ばれます．2 個: 結合長，3 個: 結合角，4 個: 二面角）．始めと終わりの値，点の数，「固定」か「緩和」を選んで「走査を開始」を押します．
3. 「走査」タブで曲線の点をクリックすると，その点の構造が 3D 表示に出ます．「この構造を使う」を押すと，その構造が作業構造になります．緩和走査の「最高点の構造を使う」は，遷移状態の探索のよい出発点です．
4. **遷移状態の探索**：遷移状態に近い構造（走査の最高点や，教科書の図をもとに作った構造）を作業構造にして，左の「発展」の「⑦ 遷移状態の探索」を押します．終わると「反応経路」タブが開き，判定（遷移状態・極小・高次の鞍点）と虚数振動数が表示されます．「反応座標の振動を見る」で，虚数振動（反応の向きの動き）がアニメーションで見られます．
5. **IRC**：判定が「遷移状態」のとき，「反応経路（IRC）をたどる」を押します．エネルギーの曲線，再生ボタン，スライダーで反応の動きを確かめられます．曲線の点をクリックすると，その構造が表示されます．
6. 「端 A の構造を使う」「端 B の構造を使う」で反応物・生成物の構造を作業構造にできます（そのあと構造最適化や振動の計算ができます）．「遷移状態に戻る」で遷移状態と，そのときの軌道・振動の結果に戻ります．
7. 下のグラフは，経路にそって大きく変わる原子間距離を示します．二面角のまわりの回転のように距離がほとんど変わらない反応では，「角度・二面角」に切り替えると，変わる角度が見られます．
8. 「CSV を保存」「XYZ を保存」「図を保存」で，結果を結果フォルダに保存できます．XYZ はフレームを並べたファイルで，ほかの分子表示ソフトでアニメーションにできます．

**数値の意味**

- 障壁は kJ/mol（eV も併記）で表示します．1 eV = 96.485 kJ/mol です．
- HCN ⇌ HNC（HF/STO-3G）では，虚数振動数は約 1249i cm⁻¹，障壁は HCN → HNC が約 290 kJ/mol，HNC → HCN が約 209 kJ/mol，反応エネルギーは約 81 kJ/mol です（小さな基底関数なので，実験値とは合いません）．
- 虚数振動数は「i」をつけて表示します（計算上は負の数として扱います）．絶対値が 20 cm⁻¹ より小さい虚数振動数は，数値誤差として数えません（注意として表示します）．
- IRC の端 B は，遷移状態の虚数振動を正の向きに動かした側です．縦軸は低い方の端を 0 にしています．
- 遷移状態の探索で判定が「遷移状態」になると，振動のタブにも「虚数振動数が 1 本（…）あり，その振動の向きが反応座標です」と表示されます．
- 遷移状態の探索で求めた振動数は，③ 振動解析の結果と同じに扱います．「振動準位」タブの IR，ラマン，熱化学も ③ のあとと同じように使えます (熱化学では虚数振動を除き，警告を出します)．「遷移状態に戻る」を押すと，これらも元に戻ります．
- 虚数振動数があっても，勾配が 0 でない構造（走査の途中の点など）は停留点ではないので，遷移状態とは表示しません．そのような構造の振動数には厳密な意味がありません．先に構造緩和をするか，遷移状態の探索をしてください．

**できないこと・注意**

- 遷移状態の探索と IRC は HF と DFT だけです（解析的なヘシアン（2 階微分）が必要なため）．MP2 / CCSD / CCSD(T) と，制限開殻（ROHF / ROKS）では使えません．緩和走査も MP2 / CCSD では使えません（固定の走査は使えます）．
- ベンゼン環のように輪になった部分の結合長や角度は走査できません（輪の一部だけを動かすと，ほかの結合が切れてしまうため）．
- 遷移状態の探索は，出発の構造が峠に近くないと，谷に落ちて「極小」になることがあります．そのときは，緩和走査の最高点などから始め直してください．
- 走査では，選んだ座標の両側のうち原子の少ない方を動かします．作業構造の重心や向きは変わりません．
- 「この構造を使う」「端 A / 端 B の構造を使う」では，原子は対称化しません（点群は 0.01 Å の許容誤差で判定します）．分子全体は，読み込んだときと同じように対称軸を x，y，z にそろえた向きに置き直しますが，画面の見え方は変わりません．エネルギー準位や振動の結果は消え，走査と IRC の結果は残ります．
- 走査の画面で，3D 表示で選んだ原子の組が動かせないとき（結合していない原子どうし，環の中の結合，一直線に並んだ二面角）は，その場で理由を表示します．
- IRC が片側の途中で進まなくなったときは，その先を普通の構造緩和で求めます．それでも終わらないときは，その側を「途中まで」と表示し，計算できたところまでの経路を残します．その側の障壁と反応エネルギーは参考値です．計算が止まったときは「刻みを … Å にしてたどり直す」で刻みを小さくしてください（DFT で起きるときは，同じ反応を HF で試すのも手です）．最大ステップ数に達したときは「最大ステップ数を … にしてたどり直す」を使うか，途中の端の構造を使って構造緩和をしてください．
- IRC を 2 つ目の向きの途中で取り消すと，たどり終えた 1 つ目の向きの経路を「片側のみ（取り消し）」として残します．
- 溶媒（IEF-PCM）や分散補正（D3(BJ)）を使っても，遷移状態の探索と IRC ができます．

### CASSCF：活性空間を選んで多配置の波動関数を計算する

HF 法は，電子が 1 つの電子配置（どの軌道に何個入るか）だけをとると考えます．結合が切れかけた分子や，ねじれたエチレンのように 2 つの軌道のエネルギーが近い分子では，この近似がうまくいきません．CASSCF 法では，HOMO と LUMO のまわりの軌道をいくつか選び（**活性空間**），その中で電子の入れ方をすべて考えて混ぜ合わせます．

#### 使い方

1. 分子を読み込み，理論を「HF」にして ① エネルギー準位を計算します（開殻の分子は計算方法を「制限」または「制限開殻」にします）．
2. 「発展」の「⑨ CASSCF（活性空間を選ぶ）」を押すと，「エネルギー準位」のタブが **活性空間を選ぶモード** になります．
3. 準位の線をクリックすると，その準位の軌道が活性空間に入ります（緑の帯とチェック印）．もう一度クリックすると外れます．縮退した軌道（π 軌道の組など）は必ず組ごと選ばれます．開殻の分子で π の組が 2 本の線に分かれて見えるとき（ラベルが同じとき）も，2 本まとめて選ばれます．
4. 準位の右の小さな ○ を押すと，その軌道の形が 3D で表示されます（縮退した準位では押すたびに次の軌道）．
5. エネルギーがほとんど同じで線が重なって見える準位（O<sub>2</sub> の 1π<sub>u</sub> と 3σ<sub>g</sub> など）は，帯が点線になり，○ の中に準位の数が出ます．線か ○ をクリックすると小さな一覧が開くので，準位ごとにチェックで出し入れし，「形を見る」で形を確かめてください．
6. 帯の上の欄に「活性空間 CAS(6 電子，6 軌道)」のように，電子と軌道の数，行列式の数，かかる時間の目安が出ます．はじめは，平面分子なら π 軌道，それ以外は HOMO−1 〜 LUMO+1 が選ばれています．「HOMO−1 〜 LUMO+1」「HOMO−2 〜 LUMO+2」「π 軌道」（平面分子だけ）のボタンでまとめて選び直すこともできます．
7. 必要なら「軌道は最適化しない（CASCI）」，スピン 2S，状態の数を選び，「実行」を押します．結果は「CASSCF」のタブに出ます．

#### 結果の見方

- **エネルギー**：CASSCF と HF の全エネルギーと，その差 ΔE = E(CASSCF) − E(HF) です．「方法」の行の「参照」は，実際に使った ① の計算（RHF か ROHF）です．同じスピンで CASSCF を計算したとき，ΔE は選んだ活性空間の中で電子配置が混ざること（**静的相関**）による安定化です．活性空間の中だけでは表せない電子相関（動的相関）は含まないので，MP2 や CCSD の相関エネルギーとは違います．
  - スピン 2S を ① と変えたとき（三重項の ROHF から一重項を計算したときなど），ΔE はスピン状態の違うもののエネルギー差なので，静的相関だけの値ではありません．
  - CASCI では軌道は ① のままで，静的相関の一部だけが入ります．状態の数を 2 以上にした CASSCF では，平均の軌道を使うので基底状態のエネルギーは少し高めになります．
  ΔE の下の文は，計算の種類に合わせてこの違いを説明します．
- **自然軌道と占有数**：CASSCF の 1 電子密度行列を対角化した軌道（自然軌道）と，その軌道に入っている電子の数（0〜2）です．HF ではどの軌道も 2 か 0（開殻の不対電子の軌道は 1）ですが，CASSCF では 1.94 や 0.06 のような中間の値になります．比べる基準は，閉殻の軌道なら 2 と 0，不対電子の軌道なら 1 です．
  - 占有数が 2 や 0 に近い（1.9 以上，0.1 以下）：HF の 1 つの電子配置でほぼ表せる状態です．
  - 1.8 や 0.2 くらい：いくつかの電子配置が混ざっています．
  - 1.0 と 1.0：2 つの軌道に電子が 1 個ずつ入ったビラジカルです（90° ねじったエチレンなど）．1 つの電子配置ではまったく表せません．
  軌道をクリックすると 3D で形が表示されます．
- **主な電子配置**：活性空間の自然軌道（左から占有数の大きい順）に電子をどう入れたかと，その重み（%）です．「2 2 2 0 0 0」は HF と同じ配置，「2 2 0 2 0 0」は 2 個の電子が上の軌道に移った配置です．↑ と ↓ は電子 1 個（α スピンと β スピン）を表します．
- **状態**（状態の数を 2 以上にしたとき）：基底状態と励起状態のエネルギーと励起エネルギーです．

- **黄色の注意**：結果が選んだ活性空間と違ってしまったときに出ます．
  - 「活性空間の軌道が入れ替わりました」：軌道の最適化の途中で，選んでいない軌道が活性空間に入り，選んだ軌道が抜けました．表の自然軌道は選んだ軌道とは別物です．縮退した組（殻）を丸ごと選ぶ，HOMO 側と LUMO 側の軌道の数をそろえる，平面分子なら「π 軌道」を使う，または CASCI で計算してください．
  - 「自然軌道の対称性がそろっていません」：縮退しているはずの軌道の占有数がそろわない，ラベルが決められない，などです．計算が対称性の崩れた解に収束したか，計算した状態そのものが縮退していて（Π 状態など），その 1 つの成分を表しています．
  - 「… 番目の状態は，… 重に縮退した準位の一部です」：状態の数が縮退した励起状態の途中で切れています．示された数に状態の数を変えてください．
  - 同じ対称性の空の軌道が形を変えただけのときは，青い欄の説明だけが出ます（よくあることで，結果はそのまま読めます）．

#### 例

| 分子（基底） | 活性空間 | 占有数 | 読み方 |
|---|---|---|---|
| N<sub>2</sub>（STO-3G） | CAS(6, 6) | σ 1.98，π 1.93 × 2，π* 0.07 × 2，σ* 0.02 | 三重結合，静的相関は小さい |
| エチレン（平面，def2-SVP） | CAS(2, 2) | π 1.91，π* 0.09 | ほぼ HF の配置 |
| エチレン（90° ねじれ，STO-3G） | CAS(2, 2) | 1.00，1.00 | ビラジカル |
| O<sub>2</sub>（三重項，ROHF，STO-3G） | CAS(8, 6) | 1.96，1.96 × 2，1.04 × 2，0.04 | ⟨S²⟩ = 2.00（三重項） |

#### 制限

- HF（RHF / ROHF）の軌道からだけ計算できます．DFT，MP2，CCSD，非制限（UHF）の設定や，溶媒（PCM）を入れた設定ではできません．
- 活性空間の軌道は CASSCF で 12 個まで，CASCI で 14 個までです．軌道が多いと行列式の数が急に増え，計算が終わらなくなります．
- σ と π が混ざった活性空間（たとえばベンゼンの HOMO−1 〜 LUMO+1）は収束に時間がかかり，軌道が入れ替わったり対称性が崩れたりしやすくなります．平面分子では「π 軌道」で選ぶと速く，意味のはっきりした結果になります．
- 釣り合いの悪い活性空間では，対称性の崩れた，エネルギーのもっと低い解があることもあります．このアプリは ① の対称な軌道から始めるので，ふつうは対称な解（化学的に意味のある解）に収束します．
- 状態のラベル（項の記号）はつけていません．CASSCF での構造緩和，CASSCF での結合長の走査，NEVPT2 などの動的相関の補正はこのアプリではできません．
- 分散力補正を入れた設定では，CASSCF と HF のエネルギーは補正を含まない値です（差 ΔE には影響しません）．

### ウォルシュ図・相関図（軌道の相関）

構造を少しずつ変えながら，各点で SCF を計算し，分子軌道のエネルギーを線でつないだ図を描きます．左の「発展」の「⑩ ウォルシュ図・相関図」から始め，結果は右のタブ「軌道の相関」に出ます．

**2 つの使い方**

- **座標を変える（ウォルシュ図）**：結合長・結合角・二面角のどれか 1 つを，始めの値から終わりの値まで変えます．H₂O の H–O–H 角を 90° から 180° まで開くと，曲がった分子（C₂ᵥ）の 3a₁ 軌道が直線分子（D∞h）の 1πᵤ 軌道へ上がっていく様子が見えます．NH₃ のような AX₃ 分子では「傘の角度」（結合と 3 回軸のなす角，90° で平面）も選べます．
- **2 つの構造を結ぶ（相関図）**：作業中の構造から 2 つ目の構造まで，あいだの構造を補間でつくります．2 つ目の構造は XYZ の貼り付け，ファイル，サンプル分子から選びます．原子は同じ順番で並べてください．向きと位置は自動でそろえます．中心原子があるとき（CH₄ など）は，結合長を保ったまま向きだけを変えるように補間します．

**図の読み方**

- 横軸は変えた座標（または補間の割合 0〜1），縦軸は軌道エネルギー（eV）です．
- 線の色は，経路全体に共通な点群（たとえば H₂O の角を変えるときは C₂ᵥ）の既約表現です．同じ色の線どうしは交差しません（非交差則）．色の違う線は交差してもかまいません．
- 左端と右端のラベルは，それぞれの構造の点群の既約表現です（例：左 3a₁ → 右 1πᵤ）．
- 実線は占有軌道，破線は空軌道，太線は HOMO です．
- 線の上をクリックすると，その点の構造でその軌道を 3D 表示に出します．スライダーと「▶ 動かす」で，構造を経路に沿って動かせます．
- 下の「既約表現の対応（相関）」は，線のつながりから読み取った対応表です．CrystOD の相関表と一致するかどうかも示します．
- 「全エネルギー」のグラフでは，占有軌道エネルギーの和（ウォルシュ則）と全エネルギーを比べられます．ウォルシュ則は定性的な目安で，形の傾向は当たっても角度の値までは当たりません．

**注意**

- 線のつなぎ方は，となりの点どうしの軌道の重なりで決めます．このとき，基底関数（原子軌道）は原子といっしょに動くものとして比べるので，どちらの原子を動かしても，分子全体が平行移動・回転しても，同じ線になります．対応がはっきりしない区間には自動で点を追加します（最大 10 点）．つなぐときは，図に出さない高い軌道も含めてすべての軌道を追いかけるので，同じ既約表現の線は，図に出ていない軌道も含めて，どの点でもエネルギーの順番を保ちます（非交差則）．上から下がってきて途中で表示の範囲（空軌道の数）に入る軌道も，線として表示します．
- 2 つ目の構造の原子の並び順が作業中の構造と対応していない（たとえば C₂H₄ の H が反対側の C についている）ときは，入れかえるべき原子を示して計算しません．
- MP2・CCSD を選んでいても，図は HF の軌道とエネルギーで描きます．
- 溶媒を選ぶと，全エネルギーにも軌道エネルギーにも溶媒の効果が入ります．分散力補正 D3(BJ) は全エネルギーだけを変え，軌道エネルギーは変えません．
- 計算時間は SCF を点の数だけ繰り返すぶんかかります（H₂O，HF/STO-3G，19 点で数秒）．
- 縮退した軌道の組に電子が一部だけ入っている構造（ねじれた C₂H₄ の HF，直線の NH₂ など）では，SCF の解が原子核の配置より低い対称性になり，同じラベル（2e など）の軌道のエネルギーがそろいません．その点は図に ▲ で示し，下に説明を出します．縮退した組をそろえて扱うには，CASSCF（⑨）が向いています．
- 図は「図を保存」で PNG に，数値は「CSV を保存」で，経路の構造は「構造を XYZ で保存」で保存できます．

### 配位子場と相互作用図：フラグメントの軌道から分子軌道を組み立てる

錯体の分子軌道は，金属イオンの軌道と配位子の軌道が混ざってできます．このアプリでは，分子を 2 つの部分（**フラグメント**）に分けて，それぞれの軌道を別々に計算し，分子軌道がフラグメントの軌道をどれだけ含んでいるかを調べます．教科書の「軌道の相互作用図」（左にフラグメント A，中央に分子，右にフラグメント B）と，結晶場・配位子場理論の「d 軌道の分裂」の図を，実際の計算から描きます．

#### 使い方

1. 分子を読み込み，電荷とスピンを設定して ① エネルギー準位を計算します．錯イオンでは電荷を忘れずに入れてください（[TiF<sub>6</sub>]<sup>2−</sup> なら −2）．
2. 「発展」の「⑪ 配位子場と相互作用図」を押すと，フラグメントを決めるダイアログが開きます．
   - **金属 + 配位子**（遷移金属を 1 個含む分子）：A = 金属イオン，B = 配位子すべてです．F<sup>−</sup>，Cl<sup>−</sup>，CN<sup>−</sup>，H<sub>2</sub>O，NH<sub>3</sub>，CO などのよく出る配位子は電荷が自動で入ります．わからない配位子は「1 個の電荷」を入力します．金属の電荷（酸化数）と「Ti⁴⁺：d⁰」のような d 電子の数が表示されます．d 電子の数が 0〜10 にならない酸化数（分子の電荷を 0 にしたときの Ti⁶⁺ など）には警告が出ます．
   - **2 つに分ける**：A に入れる原子にチェックをつけます（残りが B）．3D の分子で原子をクリックしてから「3D で選んだ原子を A にする」を押すこともできます．水なら A = O，B = H<sub>2</sub> です．
3. フラグメントごとに電荷とスピン 2S を確かめ，「実行」を押します．電荷の合計は分子の電荷と同じにします．① と同じ構造・設定なら分子の軌道は ① のものを使うので，フラグメント 2 つの SCF だけで終わります．結果は「配位子場」のタブに出ます．
4. 遷移金属を 1 個含む分子では，① を計算しただけで「配位子場」のタブの「d 軌道の分裂」が見られます．

#### 相互作用図の見方

- 左がフラグメント A，中央が分子，右がフラグメント B の軌道のエネルギーです．
- 線は「その分子軌道にフラグメント軌道がどれだけ入っているか」を表します．太いほど割合が大きく，青が A，橙が B です．「線を引く重み」のスライダーで，小さい割合の線を消せます．
- 割合は **Mulliken 型**（2 つの軌道の重なりの部分を半分ずつ分ける）です．フラグメントの軌道どうしは直交していないので，1 つの組み合わせの割合が 100 % を超えたり負になったりすることがあります（とくに広がった空軌道）．1 つの分子軌道について全部を足すと，必ず 100 % です．
- 準位にマウスを重ねると組成が出ます．例：「2t<sub>2g</sub>：Ti⁴⁺ 3d(t<sub>2g</sub>) 88 %，F<sub>6</sub><sup>6−</sup> t<sub>2g</sub> 13 %」．準位をクリックすると，その軌道の形が 3D で表示されます．フラグメントの軌道は，分子の中の位置に置いた形で表示されます．
- 「価電子付近」「すべて」で表示範囲を切り替えます．ホイールで拡大，ドラッグで移動できます．
- 1 原子のフラグメント（金属イオンなど）は，**球対称に平均した電子配置** で計算します．たとえば Fe²⁺ は d 軌道 5 個に 6 個の電子を均等に（1.2 個ずつ）入れます．このため 5 個の d 軌道は同じエネルギーにそろい，分子の中で t<sub>2g</sub> と e<sub>g</sub> に分かれるようすがよくわかります．占有数が 1.2 のような小数のときは，矢印の代わりに数字で表示します．このときスピン 2S は電子の数の偶奇の確認にだけ使います．
- 何個かの原子からなるフラグメントでも，縮退した準位が一部だけ埋まるとき（NH<sub>3</sub> を N + H<sub>3</sub> に分けたときの H<sub>3</sub> の e，CO<sub>2</sub> を C + O<sub>2</sub> に分けたときの O<sub>2</sub> の π<sub>g</sub>）は，その準位の電子を均等に分けて計算します．1 つの成分だけを埋めると対称性が壊れ，分子の向きによって結果が変わってしまうからです．この占有は 1 つの状態ではなく配置の平均なので，フラグメントの全エネルギーはふつうの SCF の解より高くなります（HF/def2-SVP の H<sub>3</sub> で 0.14 Hartree）．その差は計算して注意に表示します．
- **電荷をもつフラグメント**（Ti⁴⁺ や F<sub>6</sub><sup>6−</sup> など）は，周りに何もない状態で計算します．裸の金属イオンには周りの配位子の負の電荷がつくる電場がないので，その準位は分子の中より数十 eV も深くなります（B3LYP/def2-SVP の Ti⁴⁺ の 3d は −53 eV，HF/def2-SVP の Cr³⁺ の 3d は −36 eV）．配位子だけの陰イオンは逆に上に上がります．そこで図では，電荷をもつフラグメントの列をずらして，金属イオンの d 軌道や配位子の占有軌道が，それらが入る分子軌道の近くに来るように並べます．ずらした量は列の上に「+61.7 eV ずらして表示」のように書きます．「絶対エネルギー」を押すと，ずらさない値で表示します．ずらしても組成（線の太さ）は変わりません．

#### d 軌道の分裂の見方

- 左の「球対称（重心）」は，d の 5 個の準位のエネルギーの平均です．d の準位は，既約表現ごとに d の割合の大きい準位から選び，その電子の数の合計が金属の d 電子の数（Au³⁺ なら d⁸ の 8 個）と同じになるようにします．右は分子の対称性で分かれた準位で，既約表現（t<sub>2g</sub>，e<sub>g</sub>，e，t<sub>2</sub> など），縮退度，d の割合，電子の入り方を表示します．
- **配位子場分裂 Δ** を eV と cm<sup>−1</sup> で表示します．Δ は 2 つのセットの名前で決め，符号をそのまま残します．
  - 八面体：Δo = ε(e<sub>g</sub>) − ε(t<sub>2g</sub>)．
  - 配位原子が正八面体の位置にあり，分子全体の点群が低いとき (「八面体配位」)：Δo（平均） = e<sub>g</sub> 由来の 2 個の平均 − t<sub>2g</sub> 由来の 3 個の平均．
  - 四面体：Δt = ε(t<sub>2</sub>) − ε(e)．
  - 平面四角形（D<sub>4h</sub>）：Δ = ε(b<sub>1g</sub>) − ε(b<sub>2g</sub>)（d(x²−y²) と d(xy) の差）．
  - それ以外の形：いちばん上の準位とその下の準位の差（目安）．
- 順序が結晶場理論の予想と逆のとき（HF の [ZnCl<sub>4</sub>]<sup>2−</sup> では e が t<sub>2</sub> より上）は，Δ が負になり，そのことを警告します．d 軌道がすべて満たされた d¹⁰ の錯体では，ふつうの意味の配位子場分裂ではないことも表示します．
- **逆転した配位子場**：Au(III) や Cu(III) のように酸化数の高い後周期の金属では，金属–配位子の結合が強く共有結合的になり，d(x²−y²) の性格の多くが電子の入った結合性の軌道に移ります．このとき d の割合がいちばん大きいのは結合性の b<sub>1g</sub> ですが，d⁸ に合うのは空の反結合性の b<sub>1g</sub>（B3LYP/def2-SVP の [AuCl<sub>4</sub>]<sup>−</sup> では d 39 %，結合性のほうは d 56 %）なので，Δ はこの反結合性の準位で求め（8.73 eV），結合性の準位も灰色の準位と表の行で d の割合とともに示して，単純な配位子場の描き方が成り立つ限界であることを警告します．どのように選んでも電子の数が d 電子の数と合わないとき（配位子が電子を出し入れしている場合や，電荷・スピンの入力の誤り）は，Δ を示さずにそのことを表示します．
- 表には，d の準位ごとに，金属 d，金属 s・p，配位子 σ 型（金属の方を向いた p と s），配位子 π 型（金属の方向に垂直な p）の割合（Löwdin）を示します．注意の文は，この数字から作ります．
- 準位や表の行をクリックすると，その分子軌道が 3D で表示されます．
- **開殻の錯体を非制限法（UHF / UKS）で計算した場合**は，α スピンと β スピンの図と Δ を並べて示し，1 つの値にはまとめません．占有された d 軌道は同じスピンの d 電子との交換相互作用で大きく下がるので，α と β で値が大きく違います（HF/def2-SVP の [CrF<sub>6</sub>]<sup>3−</sup>：α 24.40 eV，β 1.08 eV）．どちらの値も配位子場理論の Δ ではありません：占有された d 準位は交換で下がり，空の準位は電子を 1 個足したときの準位を表す仮想軌道です．スペクトルと比べる Δ は d–d 励起のエネルギーで（たとえば八面体の d³ では最初のスピン許容の吸収帯が Δo），「⑥ 励起状態で d–d 励起エネルギーを計算する…」のボタンから ⑥ を開けます．
- 制限開殻（ROHF / ROKS）の軌道エネルギーは，開殻のフォック演算子の決め方（PySCF では α と β のフォック行列の平均）によって変わるので，Δ は目安です．

#### 例（B3LYP/def2-SVP）

| 錯体 | 形 | 準位（下 → 上） | Δ |
|---|---|---|---|
| [TiF<sub>6</sub>]<sup>2−</sup>（d⁰） | 正八面体 O<sub>h</sub> | t<sub>2g</sub> → e<sub>g</sub> | Δo = 2.68 eV（21,591 cm<sup>−1</sup>） |
| TiCl<sub>4</sub>（d⁰） | 正四面体 T<sub>d</sub> | e → t<sub>2</sub> | Δt = 0.73 eV |
| Cr(CO)<sub>6</sub>（d⁶） | 正八面体 O<sub>h</sub> | t<sub>2g</sub>（占有）→ e<sub>g</sub> | Δo = 7.40 eV |
| Ni(CO)<sub>4</sub>（d¹⁰） | 正四面体 T<sub>d</sub> | e → t<sub>2</sub>（どちらも占有） | Δt = 1.25 eV |
| [PtCl<sub>4</sub>]<sup>2−</sup>（d⁸） | 平面四角形 D<sub>4h</sub> | a<sub>1g</sub> → b<sub>2g</sub> → e<sub>g</sub> → b<sub>1g</sub> | Δ = ε(b<sub>1g</sub>) − ε(b<sub>2g</sub>) = 4.64 eV |
| [AuCl<sub>4</sub>]<sup>−</sup>（d⁸） | 平面四角形 D<sub>4h</sub> | b<sub>2g</sub> → e<sub>g</sub> → a<sub>1g</sub>（占有）→ b<sub>1g</sub>（空の反結合性） | Δ = 8.73 eV（逆転した配位子場の警告つき） |

#### 注意

- ここでの Δ は **軌道エネルギーの差** です．吸収スペクトル（d–d 遷移）から求める分光学的な Δ と同じではありません．電子が移るときの電子間反発の変化などが入っていないからです．実験と比べる Δ は，d–d 励起のエネルギーとして ⑥ 励起状態 や ⑨ CASSCF で求めます．DFT の汎関数や基底関数によっても値が変わります．Hartree–Fock では空軌道のエネルギーが高めに出るので，空の準位を含む Δ は大きめになりがちです．
- 陰イオンの錯体を気相で計算すると，軌道エネルギーが全体に上にずれ，HOMO が正になることがあります（電子が束縛されていない状態）．「溶媒」を設定すると，このずれは小さくなります．Δ のような差は，このずれの影響を受けにくい量です．分散力補正 D3(BJ) はエネルギーに後から足す項なので，軌道と Δ は変わりません．
- d の割合が 100 % でないのは，金属と配位子の軌道が混ざっているからです（共有結合性）．どのセットにどの種類（σ 型か π 型か，金属の s・p か）が混ざっているかは，表と注意の文で確かめてください．
- SCF の解が分子の対称性を壊すことがあります（気相の [MnF<sub>6</sub>]<sup>4−</sup> の UKS では，本来同じエネルギーの e<sub>g</sub> が 0.35 eV 分かれます）．そのときは警告が出ます．α と β を比べて読むか，対称性を意識して下げた構造で計算し直してください．

#### 制限

- 相互作用図は制限法（RHF / RKS，奇数電子のフラグメントは ROHF / ROKS）でだけ描けます．非制限の設定では「d 軌道の分裂」だけを見られます．
- フラグメントは 2 つまでです．d 軌道の分裂は，遷移金属を 1 個だけ含む分子で表示されます．
- **配位原子は正八面体なのに，分子全体の点群が低い錯体**：[Co(NH<sub>3</sub>)<sub>6</sub>]<sup>3+</sup> のサンプルは，6 個の N 原子が正八面体の位置にありますが，NH<sub>3</sub> の水素の向きのため分子全体の点群は S<sub>6</sub> です．形は「八面体配位（配位原子は正八面体の位置）」（点群 S<sub>6</sub>）と表示し，d の準位は S<sub>6</sub> のラベルで，t<sub>2g</sub> 由来の a<sub>g</sub> + e<sub>g</sub> と e<sub>g</sub> 由来の e<sub>g</sub> に分かれます（どちらが t<sub>2g</sub> 由来かは d の形で決めます）．Δo は e<sub>g</sub> 由来の 2 個と t<sub>2g</sub> 由来の 3 個の平均エネルギーの差で，t<sub>2g</sub> 由来の 3 個の間のごく小さな分裂（0.1 eV よりずっと小さい）もその幅を表示します．
- [Fe(H<sub>2</sub>O)<sub>6</sub>]<sup>2+</sup> のサンプルの点群は T<sub>h</sub>（位数 24）で，d の準位は e<sub>g</sub> と t<sub>g</sub> のラベル（O<sub>h</sub> の e<sub>g</sub> と t<sub>2g</sub> に当たる）で表示します．高スピン（2S = 4）なので，サンプルの設定（非制限）では α と β の d 準位を並べて示し，相互作用図は計算方法を「制限」にしたときだけ描けます．
- 構造がフラグメントに分けにくい分子（共有結合を切る分け方）でも計算はできますが，結果の読み方には注意が必要です．

### 結晶（バンド構造と状態密度）

分子だけでなく，周期的な結晶も計算できます．結晶の電子状態は PySCF の周期境界条件（KRKS，GTH 擬ポテンシャル，平面波で密度を表す FFTDF）で求めます．

#### 結晶を読み込む

- 「サンプル分子」の一番下にある **結晶** のグループから選べます（ダイヤモンド，ケイ素，ゲルマニウム，GaAs，ZnS，NaCl，LiF，MgO，アルミニウム，グラフェン，水素原子の鎖 2 種類）．
- 「ファイルを開く」かドラッグで **CIF**（`.cif`）と **POSCAR**（`POSCAR`，`CONTCAR`，`.vasp`．VASP 5 以降の元素名の行があるもの）を読み込めます．
- 計算には基本単位胞（原子の数が最小の単位胞）を使います．空間群は spglib（許容誤差 0.001 Å）で求めます．
- 3D 表示の上の **基本単位胞 / 慣用単位胞** で単位胞を切り替え，**周期像を表示** で単位胞の面・辺・頂点の原子を，**2×2×2** で単位胞を 2 個ずつ並べて表示します．
- 「構造」タブには空間群，結晶系，格子定数，となりの原子までの距離と数，分率座標が出ます．「CIF で保存」「POSCAR で保存」で基本単位胞を保存できます．
- 層（グラフェン）や鎖（水素原子の鎖）は，真空の方向に 10 Å ほどのすき間を入れた 3 次元の単位胞で扱います．真空の方向には k 点をとりません．
- 原子の占有率が 1 でない（不規則な）結晶と，基本単位胞の原子が 16 個より多い結晶は計算できません．

#### 計算設定

結晶を読み込むと，左の計算設定が結晶用に変わります．

- **汎関数**: LDA か PBE．
- **基底**: GTH-SZV（最小基底，C なら 2s と 2p）か GTH-DZVP（分極関数つき）．
  - Be，Ca，Sr，Ba，Pd と希ガスは，最小基底では価電子が基底関数をすべて埋めてしまい，空の軌道がありません．これでは金属や結合を正しく表せないので，GTH-SZV を選んでもこれらの元素だけ自動で GTH-DZVP を使い，そのことを結果に書きます．
  - Mg は，3s 電子 2 個だけを価電子にする擬ポテンシャル（GTH-q2，2s2p は内殻）と，それに合わせた基底（DZVP-MOLOPT-SR-GTH-q2，3p つき）を使います．内殻まで価電子にする標準の擬ポテンシャルでは，鋭い関数のためにカットオフが 300 Ha 必要になり，ノートパソコンでは計算できないためです（q2 なら 80 Ha）．どちらを使ったかは結果に書きます．
  - それでも空のバンドがないとき（基底関数がすべて埋まるとき）は，「この基底には空のバンドがありません」と表示します．バンドギャップも金属かどうかも判断できないので，GTH-DZVP を選んでください．
- **k 点の数**: 1 方向あたり 2，3，4（標準），6，8（金属の収束の確かめ用）．多いほど正確で，時間がかかります．鎖（1 次元）では設定の 4 倍の k 点をとります．これは ① の SCF の設定で，② と ③ の k 点は結晶ごとに決まります．
- 詳細設定: 平面波のカットオフ（自動では元素ごとに決めます：C，Si，Ge，Al など 80 Ha，Li，O，F，H，Zn，Ga など 120 Ha，Na，Be 200 Ha，Mg 80 Ha（GTH-q2）．K，Br，遷移金属のように PySCF に MOLOPT 版の基底しかない元素を含む結晶では，Mg 以外のすべての元素に MOLOPT 版を使い，Na を含むと 300 Ha，F を含むと 200 Ha になります．60〜300 Ha の値を自分で選ぶこともできます），スメアリング（金属で SCF を収束させるためのフェルミ分布の幅，自動は 0.2 eV）．
- 溶媒と分散力補正の設定は分子用で，結晶の計算では使いません（使わなかったことを結果に書きます）．

#### ① 結晶の SCF 計算

全エネルギー（eV と Hartree，1 原子あたりも），Löwdin 電荷，バンドギャップ（または金属かどうかとフェルミ準位）が「バンド構造」タブに出ます．結晶の軌道エネルギーには真空の基準がないので，価電子帯の上端（金属ではフェルミ準位）を 0 eV にして表示します．

- ここでのバンドギャップは「SCF の k 点と対称点の上で探した値」で，調べた k 点が少ないので本当のギャップより大きめです．② のあとに出る「バンド経路の上のバンドギャップ」（価電子帯の上端と伝導帯の下端の位置つき）の方が正確で，引用するならこちらです．
- **金属** では，k 点が少ないと全エネルギーとフェルミ準位が大きくずれます（アルミニウムでは k 点 4×4×4 と 8×8×8 で全エネルギーが約 0.3 eV 違います）．k 点を増やして全エネルギーが変わらなくなることを確かめましょう．② と ③ では，フェルミ準位を細かい k 点（アルミニウムなら 16×16×16）で求め直して 0 eV にします．

#### ② バンド構造

Brillouin ゾーンの対称点（Γ，X，L など，seekpath の経路）を結ぶ線に沿ってバンドを描きます．

- 青い線が占有されたバンド，橙色の線が空のバンドです．間接ギャップか直接ギャップかと，価電子帯の上端・伝導帯の下端の位置も示します．
- 対称点では，バンドを結晶の空間群の **既約表現** で分類します（CrystOD の表記で，GM5+ を Γ₅⁺ と表示します）．たとえばダイヤモンドの価電子帯の上端は 3 重に縮退した Γ₅⁺ です．
- 金属では，0 eV は細かい k 点で求めたフェルミ準位です（SCF の粗い k 点での値との差も表示します）．③ を別の k 点で計算したときは，③ のフェルミ準位にそろえて表示し，そのことを書き添えます．
- 対称点の名前は，既約表現の名前（空間群の標準の設定）にそろえます．三斜晶や直方晶では seekpath の名前と入れ替わることがあり，そのときはバンド図の下にどう入れ替えたかを書きます．
- 表の行か図の緑の点をクリックすると，その **結晶軌道** を 3D で表示します．その k 点で隣の単位胞に移ると位相がどう変わるか（符号が同じ，反転する，何度ずつ回る）も書き添えます．位相をそろえて実数になる結晶軌道（Γ 点や X 点など）は Re ψ（黄は正，青は負）を，複素数のまま残る結晶軌道は確率密度 |ψ|² を表示します．「単位胞 1 個 / 2×2×2」で表示する範囲を選べます．
- 「CSV を保存」でバンドの数値を，「図を保存」で図を保存できます．

#### ③ 状態密度（DOS）

アプリが結晶ごとに決めた k 点（ふつうは SCF より細かい）で，状態密度を求めます．絶縁体では 1 方向あたり 8 点（鎖では 24 点，原子が 4 個より多い基本単位胞では少なくします），金属では ② と同じ細かい k 点です．

- **元素と軌道ごと**（Löwdin）の部分状態密度を重ねて表示します．
- 金属では，0 eV はこの ③ の k 点で求めたフェルミ準位です．占有数，ICOOP / ICOHP と図の 0 eV が同じフェルミ準位にそろいます．
- **COOP / COHP**: となりの原子の組（たとえばダイヤモンドの C–C 1.545 Å）ごとに，結合性（COOP > 0，−COHP > 0）と反結合性の状態がどのエネルギーにあるかを示します．表の行をクリックすると組を切り替えます．結晶のエネルギーの 0 は真空準位ではないので，COHP では基準 E_ref（価電子帯の上端，金属ではフェルミ準位）を決めて H − E_ref S で計算します．ICOHP はこの基準の選び方で変わりますが，COOP は変わりません．COOP と COHP は最小基底（GTH-SZV）のときだけ表示します．結合の解析には原子の軌道に近い最小基底が必要で，分極関数のある大きな基底では電子を原子の組に分ける分け方に意味がなくなるからです．たとえばダイヤモンドの最近接 C–C 結合 1 本あたり（k 点 4×4×4，状態密度 8×8×8，80 Ha），GTH-SZV では −ICOHP 12.6 eV，ICOOP 0.83 ですが，GTH-DZVP では −ICOHP −33.6 eV，ICOOP −4.05 と反結合性に見えてしまいます．ほかの基底では「GTH-SZV で SCF をやり直す」ボタンが出ます（分極関数のある基底を自動で使う元素，たとえば Mg を含む結晶では表示できません）．
- **和則**: 状態密度をすべて足すと電子の数に（金属では 0 eV まで，絶縁体ではギャップの中央まで．フェルミ分布とガウス関数の幅の違いで ±0.02 個まではずれます），ICOHP をすべての原子の組（自分自身も含む）で足すと占有バンドのエネルギーの和に，ICOOP をすべての組で足すと電子の数になることを，数値で確かめられます．それぞれに ✓ か ✗ がつき，✗ があると「和則が成り立っていません」と警告が出ます．
- 基底関数がほとんど一次従属になる結晶（GTH-DZVP のアルミニウムなど）では，PySCF が一部の組み合わせを除きます．除かれた組み合わせは状態ではないので，バンド図，状態密度，和則のどれにも入れません．
- ガウス関数の幅 σ を変えられます．「CSV を保存」「図を保存」で保存できます．

#### 分子から結晶へ（水素原子の鎖）

例題「水素原子の鎖」（等間隔と二量化）で，「発展」の「分子から結晶へ」を使えます（基底は GTH-SZV）．

- 鎖を N 個の単位胞で切って両端をつないだ環状の分子（N = 6，10，14 など）を，鎖と同じ基底・擬ポテンシャル・汎関数で計算します．
- 環を 1 単位胞ぶん回すと，分子軌道は e<sup>−i2πj/N</sup> 倍になります．この j を各軌道について計算し，波数 k = 2πj/(Na) のところに環の軌道エネルギーを点で描きます．点は鎖のバンド E(k) の上に並び，N を大きくするとバンドを埋めていきます．
- 分子と結晶の軌道エネルギーは基準が違うので，環の準位全体を同じ量だけずらして，一番低い準位をバンドの底にそろえます．ずらした量は表に出ます．
- 二量化した鎖（0.9 / 1.1 Å）では，ゾーンの端 k = ±π/a にバンドギャップが開きます（Peierls 転移）．

#### 計算時間の目安（ダイヤモンド，GTH-SZV，LDA）

k 点 2×2×2 なら SCF 計算は 10 秒前後，バンド構造は 6 秒前後です．k 点 4×4×4 でも SCF 計算は 30 秒以内です（パソコンの混み具合で変わります）．

#### メモリー

- 結晶の計算は，始める前に ①②③ それぞれのメモリーの見込みを計算時間の見込みの横に表示します．
- 見込みがこのコンピューターのメモリーの 60 % を超える計算は実行しません（メモリーが足りないとコンピューター全体が止まったようになるためです）．そのときのメッセージには，その場合に効く方法だけを書きます：カットオフを下げる，k 点の数を減らす（① だけ．この設定は ②，③，「分子から結晶へ」のメモリーには影響しません），GTH-DZVP を選んでいるときは GTH-SZV にする．Mg，Be，Ca などは自動で大きな基底を使うので，基底を変えてもメモリーは減りません．
- メモリーの少ないコンピューター（8 GB，16 GB）では，PySCF が一度に使う作業用メモリーをメモリーの 20 % までにします．計算結果は変わりません．
- ② と ③ は，ふつうは多くの k 点をまとめて計算します．まとめるとメモリーが足りなくなりそうなときだけ，128 点ずつに分けて計算します（結果は同じで，時間は長くなります）．どちらで計算したかはログに書きます．
- 8 GB と 16 GB のコンピューターでも，結晶のサンプル 12 種類はすべて ①②③ を実行できる見込みです．サンプルにない金属では，8 GB で Be (hcp) の ② だけが断られる見込みです (見込み 5.2 GB，上限 4.8 GB)．16 GB で断られるものはありません．これらは，この Mac (512 GB) でメモリーの大きさを 8 GB，16 GB と仮定して求めた見込みで，実際の 8 GB や 16 GB の Mac では確かめていません．見込みは測った値の 1.1〜2.5 倍で，測った値より小さくなったことはありません (49 の測定)．

#### サンプル結晶

格子定数は各ファイルの値です．多くは標準的な実験値として入れたものですが，出どころの文献はまだ確かめていません．水素原子の鎖は，原子の間隔を決めて作ったモデルです．

| 名前 | 空間群 | 格子定数 (ファイルの値) | 自動のカットオフ |
|---|---|---|---|
| ダイヤモンド | Fd3̄m (227) | a = 3.567 Å | 80 Ha |
| ケイ素 | Fd3̄m (227) | a = 5.431 Å | 80 Ha |
| ゲルマニウム | Fd3̄m (227) | a = 5.658 Å | 80 Ha |
| ヒ化ガリウム | F4̄3m (216) | a = 5.653 Å | 120 Ha |
| 硫化亜鉛 (閃亜鉛鉱型) | F4̄3m (216) | a = 5.409 Å | 120 Ha |
| 塩化ナトリウム | Fm3̄m (225) | a = 5.640 Å | 200 Ha |
| フッ化リチウム | Fm3̄m (225) | a = 4.026 Å | 120 Ha |
| 酸化マグネシウム | Fm3̄m (225) | a = 4.212 Å | 120 Ha (Mg は GTH-q2) |
| アルミニウム (金属) | Fm3̄m (225) | a = 4.050 Å | 80 Ha |
| グラフェン (2 次元) | P6/mmm (191) | a = 2.46 Å，真空 15 Å | 80 Ha |
| 水素原子の鎖 (等間隔，モデル) | 1 次元 | H–H 1.0 Å，真空 12 Å | 120 Ha |
| 水素原子の鎖 (二量化，モデル) | 1 次元 | H–H 0.9 / 1.1 Å，真空 12 Å | 120 Ha |

#### 保存されるファイル (結晶)

| ファイル | 内容 |
|---|---|
| `<名前>-primitive.cif`，`<名前>-primitive.vasp` | 基本単位胞 (「CIF で保存」「POSCAR で保存」)． |
| `BANDS_<名前>.csv` | バンドの数値 (E − E_ref，eV)． |
| `DOS_<名前>.csv` | 状態密度，部分状態密度，選んだ組の COOP / COHP． |
| `CO_k<k 点>_band<番号>.cube` | 結晶軌道． |

#### 結晶の制限

- 扱えるのは小さな単位胞です (基本単位胞で原子 16 個まで．8 個を超えると時間とメモリーについての注意が出ます)．占有率が 1 でない (不規則な) 結晶は扱えません．
- 汎関数は LDA と PBE だけです．バンドギャップは小さく出ます．最小基底 (GTH-SZV) のギャップは定性的な目安です (Si では GTH-SZV と PBE で 2.13 eV，GTH-DZVP と LDA で 0.54 eV)．
- スピン分極，スピン軌道相互作用，ハイブリッド汎関数，結晶の構造緩和，フォノンは扱いません．
- 元素は PySCF に GTH 基底と擬ポテンシャルがあるものだけです．ないもの (たとえば Pu と Eu) は，読み込みのときに理由をつけて断ります．
- 最小基底では空の軌道がなくなる元素 (Be，Ca，Sr，Ba，Pd と希ガス) には，自動で大きな基底を使います．Mg には 3s 電子だけを価電子にする擬ポテンシャル (GTH-q2) を使います．どちらも結果に書きます．
- 計算に必要なメモリーの見込みがコンピューターのメモリーの 60 % を超える計算は実行しません (「メモリー」を参照)．8 GB と 16 GB についての記述は，メモリーの大きさを仮定して求めた見込みです．
- 金属では k 点の数で全エネルギーが大きく変わります (Al の 4×4×4 と 8×8×8 で約 0.3 eV)．k 点を増やして確かめてください．
- 自動のカットオフは 12 のサンプルについて確かめました (300 Ha の計算との差が 1 原子あたり 0.2 mHa 以内，ギャップの差 1 meV 以内．MgO は Mg の擬ポテンシャルを GTH-q2 に変える前の確認です)．サンプルにない化合物では，非磁性の NiO で 1 原子あたり 0.5 mHa の差が出た例があります．
- 計算時間の見積もりは目安です (実際の時間と 2〜3 倍ずれることがあります)．
- macOS 用にまとめたアプリ (標準版と英語版) では，自己診断の結晶の 6 段階 (ダイヤモンドの読み込みと，水素原子の鎖の SCF，バンド構造，結晶軌道，状態密度，「分子から結晶へ」) が通ります．ほかの結晶 (ダイヤモンド，シリコンなど) の計算は，ソースからの起動だけで確かめました．Windows では，結晶の計算をまだ動かしていません．

<!-- EN-CHECK: crystal calculations on Windows (.exe): update after the first workflow run of 0.3.0 -->

## 結果の保存先

結果は，保存先のフォルダの中に分子ごとのフォルダを作って保存されます．最初の保存先は `~/OrbiTUS` (Windows では `%USERPROFILE%\OrbiTUS`) で，結果は `~/OrbiTUS/<分子の名前>/` に入ります．「結果フォルダを開く」で Finder (Windows ではエクスプローラー) に表示できます．

保存先は，画面の右上の「設定」で変えられます．フォルダの場所を入力するか，「フォルダを選ぶ…」で選んでから「変更する」を押します．「既定に戻す」で `~/OrbiTUS` に戻ります．

- 変更はすぐに有効になり，次に起動したときも同じフォルダが使われます．選んだフォルダの中に，そのまま分子ごとのフォルダができます (`OrbiTUS` というフォルダは足されません)．
- 保存先を変えても，それまでの結果は元のフォルダに残ります．アプリが移動したり消したりすることはありません．
- 計算中は変更できません．フォルダの名前に空白や日本語が入っていてもかまいません．
- 起動したときに保存先のフォルダが使えないとき (USB メモリを外した，など) は，その回だけ既定のフォルダに保存し，そのことを画面に表示します．設定はそのまま残るので，フォルダが使えるようになれば次の起動から元に戻ります．
- 設定は，macOS では `~/Library/Application Support/OrbiTUS/settings.json`，Windows では `%LOCALAPPDATA%\OrbiTUS\settings.json` に保存されます．Windows のアンインストーラーはこの設定ファイルを消しますが，結果のフォルダは消しません．
- 起動オプション `--workspace` (または環境変数 `ORBITUS_WORKSPACE`) で保存先を指定したときは，そちらが優先され，「設定」では変えられません．

| ファイル | 内容 |
|---|---|
| `<名前>-finish.xyz` | 構造緩和後の構造 (授業のスクリプトと同じ名前の付け方)．自動で保存される． |
| `MO_005_HOMO.cube` など | 波動関数の cube ファイル．「cube ファイルを保存」を押したとき．VESTA でも開ける． |
| `DOS_<名前>.csv` | 状態密度 (全体と分解)，選んだ組の COOP / COHP．「CSV を保存」を押したとき． |
| `<名前>-scan.csv` | 結合長の走査の結果 (結合長と全エネルギー)．「CSV を保存」を押したとき． |
| `<名前>-DOS.png`，`<名前>-scan.png` など | 画面の図．「図を保存」を押したとき． |
| 振動の XYZ アニメーション，分子軌道ダイアグラムの HTML，結果の JSON | それぞれの保存ボタンを押したとき． |
| `<名前>-IR.csv`，`<名前>-Raman.csv`，`<名前>-thermo.csv` | IR とラマンの棒と曲線，熱化学量の表と温度変化．それぞれの「CSV を保存」を押したとき． |
| `<名前>-excited.csv`，`<名前>-uvvis.csv`，`EXC_S1_particle.cube` など | 励起状態の表，UV-vis スペクトル，遷移軌道 (正孔・電子) と差電子密度の cube． |
| `<名前>-scan-s1.xyz`，`<名前>-IRC.csv`，`<名前>-IRC.xyz` | 走査の構造 (フレームを並べた XYZ)，IRC の数値と構造． |
| `<名前>-CASSCF_6_6.csv` (CASCI では `CASCI_…`) | CASSCF のエネルギー，自然軌道の占有数，電子配置． |
| `<名前>-orbital_path.csv`，`<名前>-orbital_path.xyz` | ウォルシュ図・相関図の軌道エネルギーと，経路の構造． |
| `<名前>-fragdiagram.csv`，`<名前>-ligandfield.csv` | 相互作用図の準位と組成，d 軌道の分裂と Δ． |
| 結晶のファイル | 「結晶」の節を参照． |

## 計算の中身

| 項目 | 内容 |
|---|---|
| SCF | PySCF の RHF / UHF / ROHF と RKS / UKS / ROKS．方法「自動」は，スピンが 0 なら制限，それ以外は非制限．収束しないときは，レベルシフト，Newton 法の順に 1 回ずつやり直す．それでも収束しなければ「未収束」と表示する． |
| 電子相関 | MP2，CCSD，CCSD(T) (`pyscf.mp`，`pyscf.cc`)．参照はハートリー・フォックで，全電子を相関させる (凍結内殻なし，授業のスクリプトと同じ)．開殻では UHF を参照にする (ROHF を選んだときは ROHF の軌道を使う)．エネルギー準位図，波動関数，状態密度は参照の HF 軌道のものを表示する．構造緩和は HF の面で行い，最後の構造で相関エネルギーを求める．振動解析は HF と DFT だけ． |
| 基底関数 | STO-3G，3-21G，6-31G 系，6-311G 系，cc-pVXZ，aug-cc-pVXZ，def2 系の 24 種類 (pyscf-cli と同じ)．既定は STO-3G． |
| 汎関数 | LDA (Slater 交換 + VWN 相関)，PBE，PBE0，B3LYP，BLYP，BP86，M06，M06-2X，ωB97X．既定は B3LYP．ωB97X-D はこの版の PySCF では動かないので選べない．ωB97X に D3(BJ) を付けると ωB97X-D3(BJ) になる (「表記と定義の約束」)． |
| 構造緩和 | geomeTRIC (`pyscf.geomopt.geometric_solver`)，収束条件は geomeTRIC の既定値． |
| 振動解析 | 解析的ヘシアン (`mf.Hessian().kernel()`) と `pyscf.hessian.thermo.harmonic_analysis`．並進と回転を除いた 3N−6 個 (直線分子は 3N−5 個) の基準振動．虚数振動は負の振動数として赤で表示する．零点エネルギーは実の振動についての ½Σhν̃．IR 強度は，ヘシアンを求めるときに解く応答方程式 (CPHF) の解から得た原子分極テンソルで求める (追加の計算なし)．ラマン活性は電場をかけた SCF と勾配 19 回から求める．熱化学量は剛体回転子・調和振動子・理想気体の式を OrbiTUS の中で計算し，回転対称数 σ は画面の点群から決める． |
| 波動関数 | 原子のまわりに 3.0 Bohr 以上，最大 20 Bohr の余白をとった格子の上で分子軌道の値を求め (余白は軌道の広がりに合わせ，格子の壁の上で ψ の絶対値が等値面の最小値 0.005 より小さくなるようにとる)，等値面を描く．正を黄，負を青で表示する (VESTA と同じ)． |
| 状態密度 | 各分子軌道をガウス関数 (幅 σ，既定 0.3 eV) で広げて足し合わせる．分解は Löwdin または Mulliken の射影で，元素と角運動量 (s，p，d，f) ごとの重みを使う (授業の `calc_pyscf_dos.py` と同じ重み)． |
| 結合の解析 | 元素の組ごとの COOP (重なり密度) と COHP．結合性は COOP > 0，COHP < 0．図には COOP と −COHP を描き，占有軌道についての和 ICOOP，ICOHP を表示する．定義は下の「COOP と COHP の定義について」を参照． |
| 走査 | 等間隔の値で計算を繰り返す (3〜101 点)．「固定」は選んだ座標の小さい側だけを剛体として動かし，「緩和」は各点で geomeTRIC の拘束つき最適化をする．2 原子分子では，最低点のまわりの 5 点を通る多項式から，平衡結合長 r_e，力の定数 k，調和振動数 ν̃ = (1/2πc)√(k/μ) を見積もる．正確な値は ② 構造緩和と ③ 振動解析で求める． |
| 対称性 | CrystOD で点群を判定し，構造を標準の向き (主軸が z) に回して対称化する．分子軌道と基準振動の既約表現は指標から決め，IR / Raman 活性は選択則から決める． |
| 励起状態 | PySCF の `tdscf` (HF: CIS / TDHF，DFT: TDA / TDDFT)．小さな計算では応答行列をそのまま対角化し，大きな計算では Davidson 法で根を多めに求めて確かめる．状態の既約表現は遷移密度の指標から決める． |
| 溶媒 | PySCF の IEF-PCM (`mf.PCM()`)．ε と屈折率 n は PySCF の溶媒の表 (Minnesota Solvent Descriptor Database)．励起状態は非平衡 (ε の代わりに n²)． |
| 分散力補正 | D3(BJ) (2 体項) を OrbiTUS の中に NumPy で実装し，PySCF の分散力の入口につなぐ．エネルギー，勾配，ヘシアンに入る．参照データは `src/orbitus/data/d3/` (「ライセンスと謝辞」)． |
| 遷移状態・IRC | geomeTRIC 1.1.1 の遷移状態最適化と IRC．判定は最後の振動解析の虚数振動数の数 (絶対値 20 cm⁻¹ 以上) で行う． |
| CASSCF | `pyscf.mcscf` の CASSCF / CASCI．① で保存した分子軌道をそのまま使い，選んだ軌道を活性空間にする．状態平均は 2〜4 状態． |
| ウォルシュ図・相関図 | 経路上の各点で SCF．となりの点の軌道を，原子と一緒に動く Löwdin 直交化した原子軌道での重なりとハンガリアン法で対応させる．点群の判定の許容誤差は 0.01 Å． |
| 配位子場・相互作用図 | フラグメントごとに自分の原子の基底だけで SCF (1 原子は球対称に平均)．分子軌道の組成は W = X ∘ (C_Fᵀ S C_F X)，X = C_F⁻¹ C で厳密に求める．d 軌道の割合は Löwdin の射影． |
| 結晶 | PySCF の周期系 (KRKS)，GTH 擬ポテンシャル，FFT による密度フィッティング．k 点の経路は seekpath，空間群は spglib，既約表現は CrystOD の部品から組み立てる．「結晶」の節を参照． |

## 表記と定義の約束

### 既約表現のラベル (分子)

- ラベルの軸の取り方は CrystOD に合わせてあります．たとえば平面 D2h 分子のエチレンでは，HOMO は Mulliken の慣用の 1b₃u ではなく 1b₂u になります．エネルギー準位図と分子軌道ダイアグラムで同じラベルが出るようにするためです．
- 直線分子 (C∞v，D∞h) は σ，π，δ と g / u，原子は 1s，2p，3d のように表示します．
- 点群 D4d (S₈ 分子) のように CrystOD に指標表がない点群では，軌道と振動のラベルと活性は表示されません．計算そのものは行えます．
- 自動判定 (pymatgen) が点群の名前と対称操作の数を食い違えて返すことがあります (たとえば S₆ の錯体を Th と判定する)．このアプリは対称操作を数え直し，名前と位数がそろう点群を表示します．そのときは「構造」タブに説明が出ます．[Co(NH₃)₆]³⁺ のサンプルは S₆，[Fe(H₂O)₆]²⁺ のサンプルは Th (位数 24) として，どちらもラベルつきで表示します．
- 0.3.0 で加えた機能 (振動の選択律，励起状態，CASSCF の自然軌道，ウォルシュ図，フラグメント軌道) も，すべて同じ軸の取り方とラベルを使います．軌道は小文字 (1b₁)，状態と Γ_vib は大文字 (¹B₁，2A₁ + B₂) です．

### ベンゼンなどの B₁ と B₂

CrystOD の軸の取り方では，ベンゼンのように同じ種類の 2 回軸が 2 組ある分子で，B₁ と B₂ の名前が多くの教科書と入れ替わる場合があります．ベンゼンでは，最低の ππ* 一重項が ¹B₂u ではなく ¹B₁u と表示され，振動の Γ_vib でも B₂g と B₁g が入れ替わります．これは 0.2.3 からの性質で，0.3.0 でも変えていません．教科書と比べるときは，軸の取り方の違いに注意してください．

### 既約表現のラベル (結晶)

- 結晶のバンドの既約表現は，CrystOD の表記 (Bilbao Crystallographic Server と同じ流儀) で，GM5+ を Γ₅⁺，X1 を X₁ のように表示します．古い教科書の名前 (Γ₂₅′ など) ではありません．読み替えの表は，確かめきれていないので出していません．
- k 点の名前は，既約表現の名前 (空間群の標準の設定) にそろえます．seekpath の名前と違うとき (三斜晶，一部の直方晶) は，バンド図の下にどう入れ替えたかを書きます．
- 面心立方の U と K のように，対称線の上にある点では，その線の既約表現 (Σ₁ など) が表示されます．

### COOP と COHP の定義 (分子)

元素 A と元素 B の組について，分子軌道 i の寄与を次のように定義しています (μ は A の原子の基底関数，ν は B の原子の基底関数で，同じ原子どうしは除く．A–B と B–A の両方の向きを数える)．

- COOP_i = Σ C_μi S_μν C_νi (S は重なり行列)
- COHP_i = Σ C_μi F_μν C_νi (F は Fock 行列，単位は eV)

軌道ごとに，原子内の項とすべての組の COOP を足すと 1，COHP を足すと軌道エネルギー ε_i になります．エネルギーの原点は分子の軌道エネルギーそのもの (真空準位が 0) です．
授業のスクリプト `calc_pyscf_dos.py` は片方の向きだけを数え，COHP には Fock 行列ではなく 1 電子ハミルトニアン (h_core) を使っています．そのため，このアプリの COOP は授業のスクリプトのちょうど 2 倍になり，COHP は値が異なります (符号の意味は同じです)．この定義は 0.3.0 でも変えていません．

### COOP と COHP の定義 (結晶)

- 原子の組の数え方 (両方の向きを数える) は分子と同じです．ブロッホ表示の F(k) と S(k) を逆フーリエ変換して，原子の組ごとの実空間の行列を作ります．
- 結晶の軌道エネルギーには真空準位という共通の基準がありません．そこで COHP は H′ = F − E_ref S で計算します．E_ref は，絶縁体では価電子帯の上端，金属ではフェルミ準位 (③ の k 点で求めた値) です．バンド図と状態密度の 0 eV も同じ E_ref です．
- ICOHP は E_ref の選び方で変わりますが，COOP と ICOOP は変わりません．総和則の確かめ (ICOHP の総和 = 占有バンドのエネルギーの和) には，E_ref を引かない F の値を使います．
- COOP と COHP は最小基底 (GTH-SZV) のときだけ表示します．結合の解析には原子の軌道に近い最小基底が必要で，分極関数のある基底 (GTH-DZVP) では電子を原子の組に分ける分け方に意味がなくなるためです．ダイヤモンドの最近接 C–C 結合 1 本あたり (k 点 4×4×4，状態密度 8×8×8，80 Ha) で，GTH-SZV では −ICOHP 12.6 eV，ICOOP 0.83 ですが，GTH-DZVP では −ICOHP −33.6 eV，ICOOP −4.05 と反結合性に見えます．ほかの基底では「GTH-SZV で SCF をやり直す」ボタンが出ます．大きな基底を自動で使う元素 (Mg など) を含む結晶では，COOP と COHP は表示できません．

### ωB97X と D3(BJ)

ωB97X で分散力補正 D3(BJ) を選ぶと，PySCF の動作どおり，汎関数そのものが ωB97X-D3(BJ) (ωB97X-V から VV10 の項を除いたもの) に替わります．「方法」の行にも ωB97X-D3(BJ) と表示します．このため，補正なしの ωB97X との全エネルギーの差 (H₂O，def2-SVP で −0.94 eV) は分散力補正エネルギーではありません．分散力補正エネルギーは別に表示される E_disp です．

### LDA

分子の「LDA」と結晶の「LDA」は，どちらも Slater の交換と VWN の相関 (PySCF の `lda,vwn`) です．PySCF に `'lda'` という文字列だけを渡すと交換だけ (相関なし) の計算になり，値が違います (Si，GTH-DZVP のバンドギャップは交換と相関で 0.544 eV，交換だけで 0.431 eV)．

## 検証のまとめ

0.3.0 の機能ごとに，作った人とは別の担当が，アプリの結果を独立な方法で計算し直して比べました．下の表の数値は，その比べた結果の差の最大値です．実験値との比較ではありません (計算のしかたが正しく実装されているかの確認です)．計算はすべて CPU，倍精度 (float64) です．

| 機能 | 何と比べたか | 結果 |
|---|---|---|
| IR 強度 | 電場なしの SCF の双極子モーメントを原子座標で中心差分したもの (5 分子，UHF / UKS，ECP，溶媒を含む) | 強度の相対差 3.1×10⁻⁴ 以下，振動数の差 0.01 cm⁻¹ 以下 |
| ラマン活性 | 自分の基準振動に沿って変位させた構造での，有限電場の分極率の差分 | 相対差 1.8×10⁻⁴ 以下 (HCN の π 振動だけ 3.2×10⁻³，絶対値で 10⁻⁴)．偏光解消度の差 1.1×10⁻⁵ 以下 |
| 熱化学量 | PySCF の `thermo` (回転対称数 σ をそろえたもの) | 7×10⁻⁸ 以下．PySCF 自身の σ はベンゼンで 4 になり誤り，アプリは点群から 12 を使う |
| 振動の選択律 | 対称操作から直接求めた活性 (7 分子) | 不一致 0 |
| 励起エネルギーと振動子強度 | PySCF を直接使った計算 (20 系) | エネルギーの差 1.3×10⁻⁵ eV 以下，f の差 1.7×10⁻⁶ 以下 |
| 求めた励起状態の抜け | 応答行列の厳密対角化 (14 例) | 抜けた状態 0，エネルギーの差 8.4×10⁻⁵ eV 以下 |
| 励起状態の既約表現 | PySCF の対称性つきの計算 (アーベル群) | 62 状態すべて一致 |
| 溶媒 (IEF-PCM) | PySCF の PCM を直接組んだ計算 | 全エネルギーの差 1.5×10⁻⁸ Ha 以下，溶媒中の振動数の差 0.005 cm⁻¹ 以下，溶媒中の励起エネルギーの差 6.5×10⁻⁶ eV 以下 |
| 分散力補正 D3(BJ) | `dftd3` ライブラリ 1.7.0 (38 構造，7 組のパラメータ) | エネルギーの差 3.2×10⁻¹³ Eh 以下，勾配の差 5.2×10⁻¹³ Eh/Bohr 以下 |
| D3(BJ) を入れた振動数 | Ar₂ (HF) の全エネルギーの有限差分 | 差 0.02〜0.04 cm⁻¹ |
| 走査 | 同じ構造で別に計算した SCF，別に組んだ拘束つき最適化 | 固定 10⁻⁹ Ha 以下，緩和 1.5×10⁻⁶ Ha 以下 |
| 遷移状態 | 有限差分のヘシアン (10 例) | 虚数振動数の差 0.4 cm⁻¹ 以下 |
| IRC | 両端から別に構造緩和した極小 | エネルギーの差 5.7×10⁻⁷ Ha 以下，構造の RMSD 9.7×10⁻⁴ Å 以下．障壁は NH₃ の反転で 46.6139 と 46.6144 kJ/mol |
| 溶媒・D3(BJ) を入れた遷移状態と IRC | 別に組んだ計算 (6 例) | 障壁の差 0.03 kJ/mol 以内 |
| CASSCF | 選んだ軌道で組み直した PySCF の CASSCF (8 例) | 7 例でエネルギーの差 3.5×10⁻⁹ Ha 以下 (残りの 1 例は，軌道の最適化が別の極小に収束した例)．配置の重みの差 1.3×10⁻⁶ 以下 (H₂CO だけ 5.2×10⁻⁵) |
| ウォルシュ図・相関図 | 各点を対称性つきで別に計算したもの (20 経路) | 線のつなぎ違いなし (検証で見つかり直した例を除く)．全エネルギーの差 3.4×10⁻¹¹ Ha 以下，軌道エネルギーの差 6.3×10⁻⁶ Ha 以下．両端のラベル 266 本すべて一致 |
| フラグメント軌道の組成 | 和則と，別の計量で組んだ計算 | 組成の和 1 からのずれ 10⁻¹⁴，フラグメントごとの合計の差 2×10⁻⁶ 以下 |
| 配位子場分裂 Δ | 別に組んだ Löwdin 射影の計算 (錯体 12 例) | 差 2×10⁻⁵ eV 以下 (気相の [MnF₆]⁴⁻ の UKS だけは別の SCF の解に落ちて 8×10⁻³ eV) |
| 結晶の全エネルギーとバンド | PySCF を直接使った計算 (11 例) | 全エネルギーの差 5×10⁻¹¹ Ha 以下 (グラフェン 4.7×10⁻⁸ Ha)，バンドの差 1.7×10⁻⁴ eV 以下 (表示の桁) |
| 結晶の既約表現 | 格子の上で指標を直接計算したもの (ダイヤモンド，NaCl，GaAs，Si) | すべて一致 |
| 結晶の COOP / COHP | 実空間で直接足し合わせたもの | 最近接の ICOOP の差 10⁻¹¹，ICOOP の総和 = 電子数 (10⁻¹⁰)，ICOHP の総和 = 占有バンドのエネルギーの和 |
| 金属のフェルミ準位と状態密度 | 同じ k 点で自分で求めたフェルミ準位と状態密度 | フェルミ準位の差 10⁻¹³ eV．0 eV までの状態密度の和と電子数の差 0.02 以内 (Al，Li，Na，Cu，Al₃Li) |
| 自動のカットオフ | 300 Ha のカットオフでの計算 | 12 のサンプルで 1 原子あたり 0.2 mHa 以内，ギャップ 1 meV 以内 (MgO は Mg の擬ポテンシャルを GTH-q2 に変える前)．SiC，BN，AlP，TiC，ZnO で 1 原子あたり 0.023 mHa 以内 |
| 金属の状態密度 | フェルミ準位を別に求め直したもの (Al，Li，Na，Cu，Al₃Li) | フェルミ準位の差 10⁻¹³ eV 程度，0 eV までの積分は電子数から ±0.02 以内 |

検証で分かった限界は，次の「制限」に書いてあります．

## 制限

### 全体

- 扱う理論は HF，DFT，MP2，CCSD，CCSD(T) です．MP2，CCSD，CCSD(T) では振動解析，遷移状態の探索，IRC，緩和走査ができません．構造緩和は HF の面で行います (相関を入れた構造ではありません)．
- CCSD と CCSD(T) は計算量が基底関数の数の 6〜7 乗で増えます．小さな分子と小さな基底関数で使ってください．
- ROHF / ROKS では振動解析ができません (解析的ヘシアンがないため)．励起状態も計算できません．
- 分子軌道ダイアグラム (④) は，制限法 (閉殻は RHF / RKS，開殻は ROHF / ROKS) の計算でのみ使えます．開殻の分子では「自動」が非制限になるので，方法を「制限」にしてください．溶媒を入れずに気相で計算します．
- [Co(NH₃)₆]³⁺ と [Fe(H₂O)₆]²⁺ のサンプルでは，④ 分子軌道ダイアグラムは描けません．図を描くライブラリ (CrystOD) の中の点群の判定が，点群の名前と対称操作の数を食い違えて返すためです．ラベルつきの軌道エネルギーは ① エネルギー準位の図で見てください．
- 点群の名前と対称操作の数の食い違いを数え直す処理は 0.3.0 で加えました．0.2.3 も同じ点群の判定 (pymatgen，CrystOD 経由) を使っていました．食い違いが起こる 2 つのサンプルは 0.3.0 で加えたものです．
- 点群の判定 (pymatgen) は，x，y，z を別々に許容誤差と比べます．そのため，重なるはずの原子が許容誤差の約 1.7 倍まで離れていても，その対称操作が認められることがあります．また，ゆがんだ分子では，構造に許される最も高い点群より低い点群になることがあります．
- ゆがんだ分子では，点群が正しく決まっても，既約表現のラベルがつかないことがあります．許容誤差を変えると，つくことがあります．
- 構造緩和の結果のカードには計算方法の行がなく，設定を変えても「古い結果」の印がつきません (0.2.3 と同じです)．
- 結合を大きく伸ばしたところでは，制限計算 (RHF など) の曲線は正しい解離の極限になりません．また，SCF や CCSD が収束しない点が出ることがあります (その点は白抜きで表示され，当てはめには使われません)．
- 計算時間の見積もりは目安です．
- PyPI で配布されている macOS 用の PySCF は 1 スレッドで動きます．ベンゼンの B3LYP/6-31G* では SCF が約 2 秒，振動解析が約 90 秒かかります (Mac Studio M3 Ultra)．重い計算の前には確認の画面が出ます．
- macOS では，numpy と scipy の行列計算 (OpenBLAS) のスレッド数を 4 に抑えています (抑えないと，小さな行列の計算でスレッドが空回りして遅くなるため)．環境変数 `OPENBLAS_NUM_THREADS` を設定すれば変えられます．
- macOS では，0.3.0 を macOS 15.6 (Mac Studio M3 Ultra 1 台) だけで動かしていて，macOS 12.3〜14 では動かしていません．Windows では，まだ動かしていません．Windows 11 の PC で確かめた最後の版は 0.2.4 です (「Windows への対応」を参照)．
- Windows では，スレッド数を `OPENBLAS_NUM_THREADS=4`，`OMP_NUM_THREADS=2` に抑えています (0.2.4 から)．さらに，計算ごとに，そのときの仮想メモリの空きから PySCF のスレッド数を決めます (最大 4)．PySCF 2.15.0 は構造緩和などの勾配の計算で，1 スレッドあたり約 3.2 GB のメモリを確保しようとし，Windows ではその分の仮想メモリの空きが必要だからです．選んだスレッド数は「ログ」タブに表示されます．アプリを起動する前に環境変数 `OMP_NUM_THREADS` を設定すれば，その値をそのまま使います (`4,2` のような入れ子の指定では最初の数)．空の値や，正の整数でない値は，設定されていないものとして扱います．PySCF が使うメモリの上限 (max_memory) は，使えるメモリ (物理メモリの空きと仮想メモリの空きの小さいほう) から，スレッドあたり 3.3 GB を引いた残りをもとに決めます．Windows での速度は測っていません．

<!-- EN-CHECK: state of 0.3.0 on Windows -->

### 振動と熱化学

- 調和近似です．非調和性は入りません．
- DFT の振動解析は，交換相関エネルギーの積分の格子を PySCF の既定 (レベル 3) のままにしています．100 cm⁻¹ より低い振動数はこの格子に敏感で，Ar₂ (B3LYP-D3(BJ)/def2-SVP) の伸縮振動は 49 cm⁻¹ と出ますが，細かい格子 (レベル 9) では 64 cm⁻¹ です．そのような振動があるときは画面に注意が出ます．100 cm⁻¹ より高い振動は，格子を変えても 0.4 cm⁻¹ 以下しか変わりませんでした．
- 熱化学量の電子のエントロピーは R ln(2S+1) だけで，軌道の縮退は入れていません．50 cm⁻¹ より低い振動があると，振動のエントロピーが大きく出すぎることがあります．
- 溶媒を入れた計算では，ラマン活性はまだ計算できません．DFT と UHF のラマン活性は，独立な方法での照合をしていません．

### 弱く結合した二量体

- Ar₂ のような分子間の距離は，構造緩和よりも ⑤ 走査 (結合長，ほかの座標は「緩和」) で曲線を描いて最低点を見てください．エネルギーの面が平らなので，B3LYP の Ar₂ (D3(BJ) なし) の構造緩和は，3.9 Å から始めると 3.899 Å で「収束」と止まりましたが，エネルギーの曲線の最低点は 3.55 Å 付近でした．
- 水の二量体の緩和走査では，2.6 Å の点が収束しませんでした．

### 励起状態

- 開殻 (UHF / UKS) で，基底状態の対称性を確実に決められないとき (非アーベル群など) は，状態の記号と選択則を表示しません．
- 溶媒中の MP2 / CCSD は，HF の溶媒の分極をそのまま使います．このことは「エネルギー準位」の注意に表示されます．
- 基底状態の SCF の解が不安定なときは，TDA を使わない計算 (TDHF / TDDFT) は断られます．TDA を使ってください．
- EOM-CCSD，スピン軌道相互作用は扱いません．

### 遷移状態と IRC

- 遷移状態の構造は対称化しません (点群の判定だけ)．
- IRC の片側を「途中まで」とする処理は，実際の入力で起こしてみたことがなく，検証していません．
- 2 次元の走査や NEB のような経路探索はありません．

### CASSCF

- HF (RHF / ROHF) の軌道からだけ計算できます．溶媒を入れた設定ではできません．
- 対称性の崩れた，エネルギーのもっと低い解があることがあります (CH₄ で確認)．
- 混み合った準位の一覧は，キーボードでは Esc で閉じることしかできません．

### ウォルシュ図・相関図

- すべての軌道を追いかける線のつなぎ方 (最後の修正) は，作った人が検証の手順で 28 例以上を確かめましたが，検証の担当による確かめ直しはまだです．
- 縮退した組に電子が一部だけ入る構造では，SCF の解が対称性を壊し，同じラベルの軌道のエネルギーがそろいません (図の ▲)．

### 配位子場と相互作用図

- Δ は軌道エネルギーの差で，吸収スペクトルから求める Δ と同じではありません．開殻の錯体を UHF / UKS で計算したときの α と β の値は，どちらも配位子場理論の Δ ではありません．
- [Co(NH₃)₆]³⁺ のサンプルは NH₃ の水素の向きのため点群 S₆ です (Th ではありません)．t2g は ag + eg に，eg は eg に分かれますが，その差はごく小さい (0.1 eV よりずっと小さい) です．[Fe(H₂O)₆]²⁺ のサンプルは点群 Th で，d 軌道は eg + tg に分かれます．
- 開殻の錯体で，α か β の一方で d 電子の数に合う d 準位を選べないときは，どちらの Δ も示しません (理由を警告に表示します)．

### 結晶

結晶の制限は「結晶」の節の最後にあります．

## 計算プロセスが異常終了したとき

計算は，アプリとは別のプロセスで行います．このプロセスが結果を返さずに終了したときは，次のようになります (0.2.4 から)．

1. 同じ計算を，自動で 1 回だけ「安全モード」でやり直します．安全モードでは，行列計算を 1 スレッドで行い，PySCF が使うメモリの上限を下げます．
2. やり直しの計算プロセスが最後まで動いたら (結果が出たとき，または設定などによるふつうのエラーで止まったとき)，アプリを閉じるまで，それ以降の計算も安全モードで行います (画面の右下とログに表示されます)．速度は遅くなることがあります．
3. やり直しも異常終了したら，エラーを表示します．終了コードとその意味，メモリの状態，計算プロセスが最後に出力した文字が「ログ」タブに出ます．

Windows で「PySCF が作業用のメモリ (1 スレッドあたり約 3.2 GB の仮想メモリ) を確保できませんでした」と出たときは，ほかのアプリを閉じるか，システムドライブ (C:) の空き容量を増やしてください．ドライブの空きが少ないと，Windows は仮想メモリ (ページファイル) を大きくできません．計算を始めたときに仮想メモリの空きが少ないと，「ログ」タブに警告が出ます．

計算プロセスが出力した文字を記録できるのは，計算の準備を始めてからです．計算プロセスが起動の途中で止まったときは，終了コードだけが記録されます．

先生に知らせるときは，次のどちらかを送ってください．

- 「ログ」タブの「ログをコピー」を押し，メールなどに貼り付けたもの．
- ログのファイル `orbitus.log`．Windows では `%LOCALAPPDATA%\OrbiTUS\logs` (エクスプローラーのアドレス欄にそのまま入力すると開けます)，macOS では `~/Library/Logs/OrbiTUS` にあります．アプリを起動するたびに 1 行 (時刻，版，プロセス番号) が書かれ，計算プロセスが異常終了したときはその報告が書かれます．2 MB を超えると，古い内容は `orbitus.log.old` に移ります (Windows 版では，アプリの起動時にだけ移します)．

## 開発者向け

### 構成

計算エンジン (Python) と画面 (HTML / JavaScript) を，このコンピューターの中だけの HTTP 通信 (127.0.0.1) でつないでいます．ウィンドウは pywebview で，macOS では WKWebView，Windows では WebView2 を使います．

```
src/orbitus/
  __main__.py   起動 (ウィンドウ / ブラウザ / サーバーだけ / 自己診断)
  server.py     HTTP サーバー (標準ライブラリだけ)．API は docs/API.md
  session.py    読み込んだ構造と結果
  settings.py   設定ファイル (結果の保存先) の読み書き
  jobs.py       計算を別プロセスで実行する (1 度に 1 つ，中止できる．異常終了の診断と安全モード)
  sysinfo.py    メモリの状態，スレッド数とメモリの上限の決定，終了コードの意味，アプリのログ
  jobkinds.py   計算の種類の登録 (0.3.0 から．docs/API.md の 10.0)
  registry.py   書き出し，追加の API，構造の読み込みの登録
  i18n.py       Python の側で作る文章の言語 (日本語 / 英語)
  features/     機能ごとの登録 (core，vibspec，environment，dispersion，excited，reaction，casscf，orbdiagram，ligandfield，crystal)
  winsupport.py Windows だけの起動時の確認 (WebView2 ランタイムなど)
  engine/       計算エンジン (サーバーなしでも import して使える)
    xyzio.py      XYZ / SDF の読み書き，結合長と結合角
    options.py    基底関数と汎関数の一覧，サンプル分子の一覧，計算時間の目安
    symmetry.py   点群，対称化，既約表現，IR / Raman 活性 (CrystOD を使う)
    calc.py       SCF，電子相関，構造緩和，振動解析，結合長の走査 (PySCF，geomeTRIC)
    dos.py        状態密度の重み，COOP / COHP
    orbitals.py   波動関数の cube データ
    modiagram.py  CrystOD の分子軌道ダイアグラム
    vibspec.py，thermo.py           IR 強度，ラマン活性，熱化学量
    excited.py，excited_solver.py   励起状態
    environment.py                  溶媒 (IEF-PCM)
    d3/                             分散力補正 D3(BJ)
    geomove.py，reaction.py         走査，遷移状態，IRC
    casscf.py                       CASSCF
    orbpath.py，sympath.py          ウォルシュ図・相関図
    fragments.py，ligandfield.py    相互作用図，配位子場分裂
    crystal_*.py                    結晶 (構造，SCF とバンド，状態密度と COOP / COHP，結晶軌道，既約表現，分子から結晶へ)
  web/          画面 (ビルド不要の HTML / CSS / JavaScript，3Dmol.js を同梱)．機能ごとのファイルは web/js/features/
  data/examples/ サンプル分子 (XYZ ファイル 157 個)
  data/crystals/ サンプル結晶 (CIF と POSCAR，12 個)
  data/d3/      D3(BJ) の参照データと，その出どころ (NOTICE) とライセンス
packaging/      配布用にまとめるための設定 (PyInstaller，ディスクイメージ，Windows のインストーラー)
  make_icon.py          icon.png から icon.icns と icon.ico を作る
.github/workflows/  Windows 版のテストとビルド (GitHub Actions)
tests/          pytest
```

### 環境

```bash
uv venv --python 3.12 .venv
```

```bash
uv pip install --python .venv/bin/python -e ".[dev]"
```

- PySCF は 2.15.0 に固定しています．Windows 用の wheel が初めて配布された版で，かつ macOS (Apple Silicon) 用の wheel もある版だからです (2.15.1 には macOS arm64 用の wheel がありません)．
- CrystOD は PyPI の 0.5.x を使います．`engine/symmetry.py` は CrystOD の内部の関数をいくつか使っているので，上限を 0.6 未満にしています．
- 結晶の計算は pymatgen，spglib，seekpath，phonopy を使います．これらは CrystOD と一緒に入ります (`pyproject.toml` には直接書いていません)．
- 分散力補正のために別のパッケージを入れる必要はありません (D3(BJ) は OrbiTUS の中に実装しています)．

### テスト

```bash
.venv/bin/python -m pytest -q
```

点群，分子軌道のラベル，振動の既約表現と選択則，構造緩和，cube の規格化，電子相関のエネルギー，状態密度の和の規則，走査，HTTP API を，H2O，NH3，CH4，C6H6，CO2，O2 などで確かめます．0.3.0 の機能 (IR・ラマン・熱化学，励起状態，溶媒，D3(BJ)，遷移状態と IRC，CASSCF，ウォルシュ図，配位子場，結晶) のテストと，画面の部品を node で確かめるテストも含みます (全部で 1212 件．2026-12-23 に macOS 15.6 ですべて通りました．Mac Studio M3 Ultra で約 10〜11 分)．Windows 用の処理とスレッド数の設定のテスト，計算プロセスが異常終了したときの処理と安全モードのテストも含みます．

授業資料との比較のテストは，環境変数 `ORBITUS_LECTURE_DIR` に授業資料のフォルダを指定したとき (または，その場所を `tests/.lecture_dir` の 1 行目に書いたとき) だけ行います．

### 自己診断

実際のウィンドウの中で，アプリが自分で一連の操作 (読み込み → ① → 軌道表示 → ② → ③ → 振動の再生 → ④ → MP2 → 状態密度 → ⑤ → 保存先の変更 など 0.2.3 からの 15 段階と，0.3.0 の機能の 17 段階 (IR，ラマンと熱化学，励起状態，D3(BJ)，走査，遷移状態，IRC，CASSCF，ウォルシュ図，相互作用図，結晶の読み込み・SCF・バンド・結晶軌道・状態密度・分子から結晶へ)．合わせて 32 段階) を行い，結果と画面の画像をフォルダに書き出して終了します．新しい OS や Windows で動作を確かめるときに使います．

```bash
.venv/bin/python -m orbitus --self-test ~/Desktop/orbitus-selftest
```

アプリにまとめた版でも同じです．

```bash
dist/OrbiTUS.app/Contents/MacOS/OrbiTUS --self-test ~/Desktop/orbitus-selftest
```

`--lang en` を付けると英語で，`--lang ja` を付けると日本語で自己診断を行います．英語のときは，画面に日本語の文字が見えている段階も不合格になります．

```bash
.venv/bin/python -m orbitus --self-test ~/Desktop/orbitus-selftest --lang en
```

0.3.0 では，macOS 15.6 (Mac Studio M3 Ultra，2026-12-23) で 32 段階すべてが通りました．ソースからは日本語 (74 秒) と英語 (72 秒)，まとめたアプリでは標準版 (72.0 秒) と英語版 (69.5 秒) です．4 回とも，H₂O の HF/STO-3G の全エネルギーは −2039.847777 eV です．`--lang` も設定ファイルもなしで起動すると，標準版は日本語，英語版は英語で始まります．

`report.json` の `ok` が `true` なら合格です．終了コードは，合格が 0，不合格が 1，時間切れが 2 です．
自己診断は，指定したフォルダの中の `settings.json` と `workspace` フォルダだけを使います．ふだんの設定ファイルと結果のフォルダには触れません．

## Windows への対応

同じコードが Windows でも動くように作っています．0.2.4 では，GitHub Actions の Windows 機 (windows-latest，x64) で，次のことを確かめました．0.3.0 は，Windows ではまだ動かしていません．0.3.0 での最初の「Build Windows」(GitHub Actions) は，このコミットのあとに実行します．

- `pytest` がすべて通る (授業資料との比較だけは，資料がないので行いません)．
- PyInstaller でまとめた `OrbiTUS.exe` の自己診断 (15 段階) が，日本語と空白を含むフォルダで通る．
- 構造緩和の計算プロセスが使うメモリを，スレッド数を変えて測る．メモリが足りずに計算プロセスが異常終了しても，安全モードでのやり直しで計算が終わる．
- 1 つのプロセスが確保できるメモリを 6000 MiB に制限すると，自己診断の途中で構造緩和の計算プロセスが異常終了するが，安全モードでのやり直しが終わり，自己診断が最後まで通る．
- インストーラーで入れた版でも自己診断が通り，アンインストールできる．
- 上書きでインストールすると保存先の設定が残る．アンインストールすると設定は消え，計算結果のフォルダは残る．
- QuantumChem-TUS 0.2.0 が入っている状態で OrbiTUS のインストーラーを実行すると，古い版が削除されて OrbiTUS に置き換わる．

自己診断の数値 (H2O の全エネルギー，MP2 の相関エネルギー，振動数，H2 の走査) は，macOS 版と表示の桁まで一致します．
0.2.4 は，学生の Windows 11 の PC でも確かめました．自己診断が通り，メタンとベンゼンの構造緩和と振動解析が終わりました．Windows 10 では，まだ動かしていません．0.3.0 は，どの Windows の PC でも，まだ動かしていません．
英語の表示と英語版は，これまで macOS だけで動かしていて，Windows ではまだ動かしていません．

<!-- EN-CHECK: state of 0.3.0, of the English mode and of the English edition on Windows; self-test steps on Windows (15) -->

Windows では次の点が macOS と異なります．

- アプリと計算用のプロセスは，Python の UTF-8 モードで動きます (CrystOD が分子軌道ダイアグラムの HTML を書き出すとき，日本語 Windows の既定の文字コードでは失敗するため)．
- 起動するときに，WebView2 ランタイムと .NET Framework 4.7.2 以降があるかを調べ，ないときは案内を表示します．
- ウィンドウの大きさを画面に合わせます (1366 × 768 の画面など)．
- ログは `%LOCALAPPDATA%\OrbiTUS\logs` に書きます．
- 計算プロセスが異常終了したときは，その報告も同じ `orbitus.log` に書きます (「計算プロセスが異常終了したとき」を参照)．
- PySCF 2.15.0 には Windows 用の wheel (win_amd64) があるので，WSL は要りません．

## 配布用のファイルの作り方

### macOS (.dmg)

```bash
packaging/build_macos.sh
```

```bash
packaging/build_dmg.sh
```

1 つ目で `dist/OrbiTUS.app` (249 MB) が，2 つ目で `dist/OrbiTUS-<版>-macOS-arm64.dmg` (約 92 MB) と，その SHA-256 を書いたファイルができます．0.3.0 を Mac Studio M3 Ultra でビルドしたとき，1 つ目は標準版で 107 秒，英語版で 108 秒，2 つ目は 56 秒と 52 秒かかりました．大きさはどちらの版でもほぼ同じです．

英語版を作るには，どちらのコマンドにも `ORBITUS_EDITION=en` を付けます．

```bash
ORBITUS_EDITION=en packaging/build_macos.sh
```

```bash
ORBITUS_EDITION=en packaging/build_dmg.sh
```

`dist/OrbiTUS-<版>-en-macOS-arm64.dmg` ができます．アプリの名前はどちらの版でも `dist/OrbiTUS.app` で，一方を作るともう一方と置き換わるので，先に一方の `.dmg` を作ってから，もう一方をビルドしてください．アプリの版が指定と違うとき，`build_dmg.sh` はエラーで止まります．

`build_macos.sh` は，まとめたアプリの中のすべての実行ファイルについて，必要な macOS の版 (12.3 以下であること) と arm64 であることを調べ，合わなければ失敗します．
0.3.0 では，結晶の計算が使う seekpath，PySCF の周期系のモジュール，D3(BJ) のデータ (`data/d3/`)，サンプル結晶 (`data/crystals/`) もまとめます．結晶の計算を含む自己診断は，macOS では標準版と英語版のどちらのまとめたアプリでも通ります (「自己診断」を参照)．
numpy，scipy，orjson は，何も指定せずに入れると新しい macOS 専用の wheel になるので，古い macOS でも動く wheel に入れ替えてからビルドします．

```bash
MACOSX_DEPLOYMENT_TARGET=12.0 uv pip install --python .venv/bin/python --python-platform aarch64-apple-darwin --only-binary :all: --reinstall-package numpy --reinstall-package scipy --reinstall-package orjson "numpy==2.5.5" "scipy==1.18.1" "orjson==3.13.0"
```

### Windows (.exe)

Windows の PC (x64) に Python 3.12 と Inno Setup 6.3 以降を入れて，次を実行します．

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -SelfTest
```

`dist\` に，インストーラー (`OrbiTUS-<版>-Windows-x64-Setup.exe`)，zip，SHA-256 の一覧 (`SHA256SUMS-Windows-x64.txt`) ができます．使うパッケージの版は `packaging/requirements-windows.txt` で固定しています (macOS で確かめた版と同じです)．

英語版を作るには，`-Edition en` を付けます (または環境変数 `ORBITUS_EDITION=en` を設定します)．

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -Edition en -SelfTest
```

先に標準版のアプリのフォルダを作り，その写しから英語版を作ります．`dist\OrbiTUS` をすでに作ってあるときは，`-Edition en -ReuseApp` でそのまま使えます．インストーラー (`OrbiTUS-<版>-en-Windows-x64-Setup.exe`)，zip，SHA-256 の一覧 (`SHA256SUMS-Windows-x64-en.txt`) は `dist\en\` にできます．

Windows の PC がなくても，GitHub Actions の「Build Windows」(`.github/workflows/build-windows.yml`) を手動で実行すれば，テスト，ビルド，自己診断，インストールの確認までを行い，できたファイルを Artifacts に置きます．
標準版と英語版の両方を作ります (Artifacts の `OrbiTUS-Windows-x64` と `OrbiTUS-Windows-x64-en`)．0.3.0 と英語版では，まだ実行していません．最初の実行は，このコミットのあとです．

<!-- EN-CHECK: the workflow has not yet built the English edition on GitHub; update after the first run -->

### 署名について

どちらのファイルにも，開発元を証明する署名はありません (macOS は仮の署名だけで公証なし，Windows はコード署名なし)．そのため，初めて開くときに「ダウンロードとインストール」に書いた操作が必要です．
この警告をなくすには，macOS では Apple Developer Program の Developer ID での署名と公証が，Windows ではコード署名の証明書が必要です．

## ライセンスと謝辞

MIT License ([LICENSE](LICENSE))．次のソフトウェアを使っています．

- [PySCF](https://pyscf.org/) (Apache-2.0)
- [geomeTRIC](https://github.com/leeping/geomeTRIC) (BSD-3-Clause)
- [CrystOD](https://pypi.org/project/CrystOD/) (MIT)
- [3Dmol.js](https://3dmol.csb.pitt.edu/) (BSD-3-Clause，`src/orbitus/web/vendor/` に同梱)
- [pywebview](https://pywebview.flowrl.com/) (BSD-3-Clause)
- 結晶: [pymatgen](https://pymatgen.org/) (MIT)，[spglib](https://spglib.readthedocs.io/) (BSD-3-Clause)，[seekpath](https://github.com/giovannipizzi/seekpath) (MIT)，[phonopy](https://phonopy.github.io/phonopy/) (BSD-3-Clause)．どれも CrystOD と一緒に入るもの．

### D3(BJ) のデータについて

分散力補正 D3(BJ) の計算のコードは，Grimme らの論文 (S. Grimme, J. Antony, S. Ehrlich, H. Krieg, J. Chem. Phys. 132, 154104 (2010)；S. Grimme, S. Ehrlich, L. Goerigk, J. Comput. Chem. 32, 1456 (2011)) の式から OrbiTUS のために書いたものです．数値の表 (C6 の参照値，参照系の配位数，⟨r⁴⟩/⟨r²⟩，共有結合半径) は，次のパッケージのデータファイルから読み取って `src/orbitus/data/d3/d3bj_reference.npz` にまとめました．

- [tad-dftd3](https://pypi.org/project/tad-dftd3/) 0.7.0 (Apache-2.0)
- [tad-mctc](https://pypi.org/project/tad-mctc/) 0.11.3 (Apache-2.0)

減衰のパラメータ (s6，s8，a1，a2) は `dftd3` の Python パッケージ 1.7.0 のパラメータの表 (`parameters.toml`) から取りました．tad-dftd3 0.7.0 の同じ表と同じ値です．`dftd3` (LGPL) と tad-dftd3 のコードは含んでいません．出どころの詳細は [`src/orbitus/data/d3/NOTICE`](src/orbitus/data/d3/NOTICE)，ライセンスの本文は [`src/orbitus/data/d3/LICENSE-Apache-2.0`](src/orbitus/data/d3/LICENSE-Apache-2.0) にあります．元素は H から Rn まで (Z ≤ 86) を使います．
