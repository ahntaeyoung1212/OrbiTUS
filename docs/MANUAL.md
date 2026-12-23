# OrbiTUS manual

English | [日本語](MANUAL.ja.md) | [Back to the README](../README.md)

This is the full manual of OrbiTUS 0.3.0: all features, the conventions behind the numbers, how the results were checked, the limits, and how to build the app. For a first look, read the [README](../README.md).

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

The files for distribution are on the [Releases](https://github.com/ahntaeyoung1212/OrbiTUS/releases) page.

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
- The English mode and the English edition have been run on macOS 15.6 and on the Windows machine of GitHub Actions (see "Windows support"). They have not yet been run on a Windows PC.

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
- In the packaged app for macOS (both editions), the six crystal steps of the self-test pass: loading diamond, and for the hydrogen chain the SCF, the band structure, a crystal orbital, the density of states and "From molecules to crystals". On the Windows machine of GitHub Actions, the same six steps pass in the packaged app and in the installed copy (see "Windows support"). Calculations of other crystals (diamond, silicon and others) have been run only from source on macOS. Crystal calculations have not yet been run on a Windows PC.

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
- On macOS, 0.3.0 has been run only on macOS 15.6 (one Mac Studio with M3 Ultra), not on macOS 12.3 to 14. On Windows, 0.3.0 has been run only on the Windows machine of GitHub Actions, and not yet on a Windows PC. The last version confirmed on a Windows 11 PC is 0.2.4 (see "Windows support").
- On Windows, the numbers of threads are limited to `OPENBLAS_NUM_THREADS=4` and `OMP_NUM_THREADS=2` (from 0.2.4). In addition, the number of PySCF threads is decided for each calculation from the virtual memory that is free at that time (at most 4). The reason is that PySCF 2.15.0 tries to allocate about 3.2 GB of memory per thread in gradient calculations such as geometry optimization, and Windows needs that much free virtual memory. The chosen number of threads is shown in the "Log" tab. If you set the environment variable `OMP_NUM_THREADS` before starting the app, that value is used as it is (for a nested value such as `4,2`, the first number). An empty value, or a value that is not a positive integer, is treated as not set. The memory limit of PySCF (max_memory) is decided from what remains after subtracting 3.3 GB per thread from the available memory (the smaller of the free physical memory and the free virtual memory). The speed on Windows has not been measured.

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

The tests check the point groups, the labels of molecular orbitals, the irreducible representations and selection rules of vibrations, geometry optimization, the normalization of cube data, correlation energies, the sum rules of the density of states, scans and the HTTP API with H2O, NH3, CH4, C6H6, CO2, O2 and others. They also include tests of the features of 0.3.0 (IR, Raman and thermochemistry, excited states, solvent, D3(BJ), transition states and IRC, CASSCF, Walsh diagram, ligand field, crystals) and tests that check parts of the user interface with node (1215 tests; on 2026-12-23 all of them passed on macOS 15.6, in about 10 to 11 minutes on a Mac Studio with M3 Ultra). Tests of the processing for Windows and the thread settings, and of the handling of an abnormally ended calculation process and safe mode, are also included.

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

The same code is written to run on Windows as well. For 0.3.0, the following was checked on the Windows machine of GitHub Actions (windows-latest, x64) on 2026-12-23.

- `pytest` passes (1215 tests; 18 of them are not run: 11 need the course material, which is not there, and 7 do not apply to that machine). The tests also passed in four more runs on separate Windows machines.
- The self-test (32 steps) of `OrbiTUS.exe` packaged with PyInstaller passes in a folder whose name contains Japanese characters and spaces. The window on that machine is small (984 × 633 inside); the self-test runs at that size.
- The memory used by the calculation process of a geometry optimization was measured with different numbers of threads. Even when the calculation process ends abnormally because of too little memory, the calculation finishes in the repeated run in safe mode.
- When the memory that one process can allocate is limited to 6000 MiB, the calculation process of the geometry optimization ends abnormally during the self-test, but the repeated run in safe mode finishes and the self-test passes to the end.
- The version installed with the installer also passes the self-test and can be uninstalled.
- Installing over an existing version keeps the setting of the results folder. Uninstalling deletes the settings, and the folder with the results stays.
- When the OrbiTUS installer is run with QuantumChem-TUS 0.2.0 installed, the old version is removed and replaced by OrbiTUS.
- The English edition is made from the same app folder. Installed over the standard edition, it keeps the settings and passes the self-test in English without any option.

The physical numbers that the self-test reports (energies, frequencies, intensities, excitation energies, the transition state, the barriers of the IRC, CASSCF, the bands of the crystal) agree with the macOS version to the digits shown.
0.2.4 was also checked on a student's Windows 11 PC. The self-test passed, and the geometry optimization and vibrational analysis of methane and benzene finished. The app has not yet been run on Windows 10. 0.3.0 has been run only on the Windows machine of GitHub Actions, and not yet on a Windows PC.
The same holds for the English mode and the English edition.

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

Even without a Windows PC, you can run "Build Windows" (`.github/workflows/build-windows.yml`) of GitHub Actions manually. It runs the tests, the build, the self-test and the check of the installation, and puts the files in Artifacts. It builds both editions (`OrbiTUS-Windows-x64` and `OrbiTUS-Windows-x64-en` in Artifacts). It was run with 0.3.0 and both editions on 2026-12-23 (see "Windows support"). Two more workflows are started by hand and build nothing: "Windows tests (repeated)" runs the tests four times in parallel on Windows machines, and "Windows diagnostics" repeats one calculation (the IRC of HCN ⇌ HNC in water) and records every point of the path.

### Signatures

Neither file has a signature that proves who developed it (macOS: ad-hoc signature only, not notarized; Windows: no code signature). This is why the steps described in "Download and installation" are needed the first time you open the app.
To remove these warnings, macOS needs signing with a Developer ID of the Apple Developer Program and notarization, and Windows needs a code-signing certificate.

## License and acknowledgments

MIT License ([LICENSE](../LICENSE)). OrbiTUS uses the following software.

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

The damping parameters (s6, s8, a1, a2) were taken from the parameter table (`parameters.toml`) of the Python package `dftd3` 1.7.0. The values are the same as in the corresponding table of tad-dftd3 0.7.0. The code of `dftd3` (LGPL) and tad-dftd3 is not included. Details of the sources are in [`src/orbitus/data/d3/NOTICE`](../src/orbitus/data/d3/NOTICE), and the text of the license is in [`src/orbitus/data/d3/LICENSE-Apache-2.0`](../src/orbitus/data/d3/LICENSE-Apache-2.0). Elements from H to Rn (Z ≤ 86) are used.
