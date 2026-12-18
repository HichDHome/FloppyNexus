# =====================================================================
#  nfc-playnite-export.ps1 : exporte la bibliotheque Playnite en JSON
#
#  Appele par nfc-biblio.py (Python) via PowerShell 32 bits :
#  la base Playnite est une LiteDB x86, on la lit avec la LiteDB.dll
#  embarquee dans l'installation de Playnite, en lecture seule.
#
#  Sortie (stdout) : tableau JSON [{nom, source, game_id, installe, pegi}]
#  Journal des problemes (stderr) : n'abime pas la sortie JSON.
# =====================================================================
$ErrorActionPreference = 'Stop'

function Ecrire-Erreur([string]$message) {
    [Console]::Error.WriteLine($message)
    exit 1
}

# --- retrouver LiteDB.dll ------------------------------------------------
$dll = @(
    (Join-Path $env:LOCALAPPDATA 'Playnite\LiteDB.dll'),
    (Join-Path $env:ProgramFiles 'Playnite\LiteDB.dll'),
    (Join-Path ${env:ProgramFiles(x86)} 'Playnite\LiteDB.dll')
) | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
if (-not $dll) { Ecrire-Erreur "LiteDB.dll introuvable : Playnite n'est pas installe." }
try {
    [Reflection.Assembly]::LoadFrom($dll) | Out-Null
} catch {
    Ecrire-Erreur "LiteDB.dll ($dll) n'a pas pu etre chargee : $($_.Exception.Message)"
}

$baseBiblio = Join-Path $env:APPDATA 'Playnite\library'
$fichierJeux = Join-Path $baseBiblio 'games.db'
if (-not (Test-Path -LiteralPath $fichierJeux)) {
    Ecrire-Erreur "Base Playnite introuvable : $fichierJeux"
}

# --- copie de travail -----------------------------------------------------
# On ne lit JAMAIS la base de Playnite en place : une copie temporaire
# evite tout contact entre LiteDB et Playnite (verrous, ecriture), meme
# si Playnite tourne. Les copies sont supprimees a la fin.
$travail = Join-Path $env:TEMP ("PlayniteExport-" + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Path $travail -Force | Out-Null
foreach ($nom in @('games.db', 'ageratings.db', 'sources.db')) {
    $src = Join-Path $baseBiblio $nom
    if (Test-Path -LiteralPath $src) {
        try {
            Copy-Item -LiteralPath $src -Destination (Join-Path $travail $nom) -Force
        } catch {
            Nettoyer-Travail
            Ecrire-Erreur "Copie de $nom impossible : Playnite refuse l'acces. Ferme Playnite puis relance l'export. ($($_.Exception.Message))"
        }
    }
}

function Nettoyer-Travail {
    Remove-Item -LiteralPath $travail -Recurse -Force -ErrorAction SilentlyContinue
}

function Ouvrir-Biblio([string]$nom) {
    $cs = New-Object LiteDB.ConnectionString("Filename=$(Join-Path $travail $nom);ReadOnly=true")
    return New-Object LiteDB.LiteDatabase($cs)
}

try {
    $dbJeux = Ouvrir-Biblio 'games.db'
} catch {
    Nettoyer-Travail
    Ecrire-Erreur "La copie de la base Playnite est illisible : relance l'export (relance aussi Playnite une fois s'il restait des restes d'un arret brutal). ($($_.Exception.Message))"
}

# --- correspondances nom -> GUID ----------------------------------------
$pegis = @{}
$sources = @{}
try {
    $dbAges = Ouvrir-Biblio 'ageratings.db'
    foreach ($d in $dbAges.GetCollection('AgeRating').FindAll()) {
        $pegis[$d.AsDocument['_id'].AsGuid.ToString()] = $d.AsDocument['Name'].AsString
    }
} catch { Write-Output '' | Out-Null }   # classifications absentes : pas grave

try {
    $dbSources = Ouvrir-Biblio 'sources.db'
    foreach ($d in $dbSources.GetCollection('GameSource').FindAll()) {
        $sources[$d.AsDocument['_id'].AsGuid.ToString()] = $d.AsDocument['Name'].AsString
    }
} catch { Write-Output '' | Out-Null }

# Plugins officiels Playnite : libelle quand aucune bibliotheque nommee
$plugins = @{
    '{7e4fbb5e-2ae3-48d4-8ba0-6b30e7a4e287}' = 'Xbox'
    '{00000002-dbd1-46c6-b5d0-b1ba559d10e4}' = 'Epic'
    '{cb91dfc9-b977-43bf-8e70-55f46e410fab}' = 'Steam'
    '{aebe8b7c-6dc3-4a66-af31-e7375c6b5e9e}' = 'GOG'
    '{402674cd-4af6-4886-b6ec-0e695bfa0688}' = 'Battle.net'
    '{c2f038e5-8b92-4877-91f1-da9094155fc5}' = 'PlayStation'
    '{85dd7072-2f20-4e76-a007-41035e390724}' = 'Ubisoft Connect'
}

# --- lecture des jeux ----------------------------------------------------
$jeux = New-Object System.Collections.Generic.List[object]
foreach ($d in $dbJeux.GetCollection('Game').FindAll()) {
    $doc = $d.AsDocument
    $pluginGuid = '{' + [string]$doc['PluginId'].AsGuid + '}'
    $sourceGuid = ''
    if ($doc['SourceId'] -ne $null -and $doc['SourceId'] -ne [LiteDB.BsonValue]::Null) {
        $sourceGuid = $doc['SourceId'].AsGuid.ToString()
    }
    $nom = if ($doc['Name'] -ne [LiteDB.BsonValue]::Null) { $doc['Name'].AsString } else { '' }
    if (-not $nom) { continue }

    $source = $null
    if ($sourceGuid -and $sources.ContainsKey($sourceGuid)) { $source = $sources[$sourceGuid] }
    if (-not $source -and $plugins.ContainsKey($pluginGuid)) { $source = $plugins[$pluginGuid] }
    if (-not $source) { $source = 'Playnite' }

    $pegi = ''
    try {
        $ids = $doc['AgeRatingIds']
        if ($ids -ne $null -and $ids.Count -gt 0) {
            $g = $ids[0].AsGuid.ToString()
            if ($pegis.ContainsKey($g)) { $pegi = $pegis[$g] }
        }
    } catch { Write-Output '' | Out-Null }

    $jeux.Add([ordered]@{
        nom      = $nom
        source   = $source
        game_id  = if ($doc['GameId'] -ne [LiteDB.BsonValue]::Null) { $doc['GameId'].AsString } else { '' }
        installe = ($doc['IsInstalled'] -eq $true)
        pegi     = $pegi
    })
}

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
# fermer les bases avant de supprimer les copies
foreach ($db in @($dbJeux, $dbAges, $dbSources)) {
    if ($db) { try { $db.Dispose() } catch { Write-Output '' | Out-Null } }
}
Nettoyer-Travail
$jeux | ConvertTo-Json -Depth 2 -Compress
