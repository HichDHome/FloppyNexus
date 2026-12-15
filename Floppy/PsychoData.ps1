$ErrorActionPreference = "Stop"

$BasePath = Split-Path -Parent $MyInvocation.MyCommand.Path
$FavorisFile = Join-Path $BasePath "favoris.json"
$HistoriqueFile = Join-Path $BasePath "historique.json"

foreach ($file in @($FavorisFile, $HistoriqueFile)) {
    if (-not (Test-Path -LiteralPath $file)) {
        Set-Content -LiteralPath $file -Value "[]" -Encoding UTF8
    }
}

function Read-JsonList {
    param([Parameter(Mandatory)][string]$Path)
    try {
        $raw = Get-Content -LiteralPath $Path -Raw -Encoding UTF8
        if ([string]::IsNullOrWhiteSpace($raw)) { return @() }
        $value = ConvertFrom-Json -InputObject $raw -ErrorAction Stop
        if ($null -eq $value) { return @() }
        return @($value)
    } catch {
        Write-Warning "Fichier JSON illisible ($Path) : $($_.Exception.Message)"
        return @()
    }
}

function Write-JsonList {
    param([Parameter(Mandatory)][string]$Path, [object[]]$Items)
    ConvertTo-Json -InputObject @($Items) -Depth 6 |
        Set-Content -LiteralPath $Path -Encoding UTF8
}

function Ajouter-Historique {
    param([string]$Titre, [int]$ID)
    $items = @(Read-JsonList -Path $HistoriqueFile)
    $items += [pscustomobject]@{ Date = Get-Date; Titre = $Titre; ID = $ID }
    Write-JsonList -Path $HistoriqueFile -Items @($items | Select-Object -Last 100)
}

function Ajouter-Favori {
    param([string]$Titre, [int]$ID)
    $items = @(Read-JsonList -Path $FavorisFile)
    if (@($items | Where-Object { [int]$_.ID -eq $ID }).Count -gt 0) {
        Write-Host "Déjà présent dans les favoris." -ForegroundColor Yellow
        return
    }
    $items += [pscustomobject]@{ Titre = $Titre; ID = $ID }
    Write-JsonList -Path $FavorisFile -Items $items
    Write-Host "AJOUTÉ AUX FAVORIS." -ForegroundColor Green
}

function Rechercher-Wikipedia {
    param([Parameter(Mandatory)][string]$Recherche)

    $query = [uri]::EscapeDataString($Recherche.Trim())
    $uri = "https://fr.wikipedia.org/w/api.php?action=query&list=search&format=json&utf8=1&srlimit=10&srsearch=$query"
    try {
        $response = Invoke-RestMethod -Uri $uri -Method Get -TimeoutSec 15 -ErrorAction Stop
        $results = @($response.query.search)
        return @($results | ForEach-Object {
            [pscustomobject]@{
                title = [System.Net.WebUtility]::HtmlDecode([string]$_.title)
                snippet = [System.Net.WebUtility]::HtmlDecode(([string]$_.snippet -replace '<[^>]+>', ''))
                pageid = [int]$_.pageid
            }
        })
    } catch {
        Write-Host "Erreur API Wikipedia : $($_.Exception.Message)" -ForegroundColor Red
        return @()
    }
}

function Obtenir-Entite-Wikipedia {
    param([Parameter(Mandatory)][int]$ID)
    $uri = "https://fr.wikipedia.org/w/api.php?action=query&pageids=$ID&prop=extracts&exintro=1&explaintext=1&format=json"
    try {
        $response = Invoke-RestMethod -Uri $uri -Method Get -TimeoutSec 15 -ErrorAction Stop
        return $response.query.pages.PSObject.Properties.Value | Select-Object -First 1
    } catch {
        Write-Host "Erreur API Wikipedia : $($_.Exception.Message)" -ForegroundColor Red
        return $null
    }
}

function Afficher-Entete {
    Clear-Host
    Write-Host ""
    Write-Host "========================================================" -ForegroundColor Cyan
    Write-Host "                     PSYCHODATA" -ForegroundColor Cyan
    Write-Host "========================================================" -ForegroundColor Cyan
    Write-Host "TERMINAL DE RECHERCHE PSYCHOLOGIQUE (WIKIPEDIA)"
    Write-Host ""
}

function Afficher-Resultats {
    param([object[]]$Resultats)
    Clear-Host
    Write-Host "`nRESULTATS`n"
    for ($i = 0; $i -lt $Resultats.Count; $i++) {
        Write-Host "$($i + 1) - $($Resultats[$i].title)" -ForegroundColor Yellow
        if ($Resultats[$i].snippet) { Write-Host "    $($Resultats[$i].snippet)" }
        Write-Host ""
    }
    Write-Host "0 - RETOUR"
}

function Afficher-Fiche {
    param([Parameter(Mandatory)]$Resultat)
    $article = Obtenir-Entite-Wikipedia -ID ([int]$Resultat.pageid)
    Clear-Host
    Write-Host "`n========================================================" -ForegroundColor Green
    Write-Host "                       RESULTAT" -ForegroundColor Green
    Write-Host "========================================================`n"
    Write-Host "TITRE :" -ForegroundColor Yellow
    Write-Host $Resultat.title
    Write-Host "`nDESCRIPTION :" -ForegroundColor Yellow
    $description = [string]$article.extract
    if ($description.Length -gt 500) { $description = $description.Substring(0, 497) + "..." }
    if ($description) { Write-Host $description } else { Write-Host "AUCUNE DESCRIPTION." }
    Write-Host "`nIDENTIFIANT :" -ForegroundColor Yellow
    Write-Host $Resultat.pageid
    $url = "https://fr.wikipedia.org/?curid=$($Resultat.pageid)"
    Write-Host "`nURL :" -ForegroundColor Yellow
    Write-Host $url
    Ajouter-Historique -Titre $Resultat.title -ID ([int]$Resultat.pageid)
    Write-Host "`n[F] FAVORI"
    Write-Host "[ENTREE] RETOUR"
    if ((Read-Host) -eq "F") { Ajouter-Favori -Titre $Resultat.title -ID ([int]$Resultat.pageid) }
}

function Afficher-Favoris {
    Clear-Host
    Write-Host "`nFAVORIS`n"
    foreach ($item in (Read-JsonList -Path $FavorisFile)) { Write-Host "- $($item.Titre)" }
    Read-Host "`nENTREE POUR CONTINUER" | Out-Null
}

function Afficher-Historique {
    Clear-Host
    Write-Host "`nHISTORIQUE`n"
    foreach ($item in (Read-JsonList -Path $HistoriqueFile | Sort-Object Date -Descending | Select-Object -First 30)) {
        Write-Host "- $($item.Titre)"
    }
    Read-Host "`nENTREE POUR CONTINUER" | Out-Null
}

do {
    Afficher-Entete
    Write-Host "1 - RECHERCHE LIBRE`n"
    Write-Host "2 - DECOUVERTE ALEATOIRE`n"
    Write-Host "3 - FAVORIS`n"
    Write-Host "4 - HISTORIQUE`n"
    Write-Host "0 - QUITTER`n"
    $Choix = Read-Host "CHOIX"

    switch ($Choix) {
        "1" {
            $Recherche = (Read-Host "RECHERCHE").Trim()
            if (-not $Recherche) { continue }
            $R = @(Rechercher-Wikipedia -Recherche $Recherche)
            if ($R.Count -eq 0) { Write-Host "AUCUN RESULTAT"; Start-Sleep -Seconds 1; continue }
            Afficher-Resultats -Resultats $R
            $rawIndex = Read-Host "SELECTION"
            if ($rawIndex -notmatch '^\d+$') { continue }
            $index = [int]$rawIndex
            if ($index -eq 0) { continue }
            if ($index -ge 1 -and $index -le $R.Count) { Afficher-Fiche -Resultat $R[$index - 1] }
        }
        "2" {
            $themes = @("psychologie","biais cognitif","neuroscience","mémoire","émotion","intelligence","apprentissage","Bandura","Piaget","Milgram","conformisme")
            $R = @(Rechercher-Wikipedia -Recherche (Get-Random $themes))
            if ($R.Count -gt 0) { Afficher-Fiche -Resultat (Get-Random $R) }
            else { Write-Host "Aucun résultat."; Start-Sleep -Seconds 1 }
        }
        "3" { Afficher-Favoris }
        "4" { Afficher-Historique }
    }
} while ($Choix -ne "0")
