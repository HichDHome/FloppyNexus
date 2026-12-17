$ErrorActionPreference = "SilentlyContinue"

$BasePath = Split-Path -Parent $MyInvocation.MyCommand.Path

$FavorisFile = Join-Path $BasePath "favoris.json"
$HistoriqueFile = Join-Path $BasePath "historique.json"

if (!(Test-Path $FavorisFile)) { "[]" | Set-Content $FavorisFile }
if (!(Test-Path $HistoriqueFile)) { "[]" | Set-Content $HistoriqueFile }

function Afficher-Entete {

    Clear-Host

    Write-Host ""
    Write-Host "========================================================" -ForegroundColor Cyan
    Write-Host "                     PSYCHODATA" -ForegroundColor Cyan
    Write-Host "========================================================" -ForegroundColor Cyan
    Write-Host ""
    Write-Host "TERMINAL DE RECHERCHE PSYCHOLOGIQUE (WIKIPEDIA)"
    Write-Host ""
}

function Ajouter-Historique {

    param($Titre,$ID)

    try {

        $Hist = Get-Content $HistoriqueFile -Raw | ConvertFrom-Json

        $Objet = @{
            Date = (Get-Date)
            Titre = $Titre
            ID = $ID
        }

        $NouvelleListe = @($Hist) + $Objet

        $NouvelleListe |
        Select-Object -Last 100 |
        ConvertTo-Json -Depth 5 |
        Set-Content $HistoriqueFile
    }
    catch {}
}

function Ajouter-Favori {

    param($Titre,$ID)

    try {

        $Fav = Get-Content $FavorisFile -Raw | ConvertFrom-Json

        if ($Fav.ID -contains $ID) {
            return
        }

        $Objet = @{
            Titre = $Titre
            ID = $ID
        }

        (@($Fav) + $Objet) |
        ConvertTo-Json -Depth 5 |
        Set-Content $FavorisFile

        Write-Host ""
        Write-Host "AJOUTE AUX FAVORIS." -ForegroundColor Green

        Start-Sleep 1
    }
    catch {}
}

function Rechercher-Wikipedia {

    param([string]$Recherche)

    # URL de l'API Wikipedia (langue française par défaut, mais on peut changer)
    $URL = "https://fr.wikipedia.org/w/api.php?action=query&list=search&prop=info&inprop=url&utf8=&format=json&srsearch=$([uri]::EscapeDataString($Recherche))"

    try {
        # Augmenter le nombre de résultats et l'offset pour obtenir plus d'extraits
        $Resultat = Invoke-RestMethod -Uri $URL -UseBasicParsing
        # Nettoyage : on garde seulement les champs essentiels
        return [PSCustomObject]@{
            title   = ($Resultat.query.search | Where-Object { $_.title -like "*$Recherche*" })[0].title
            snippet = $Resultat.query.search[0].snippet
            pageid  = $Resultat.query.search[0].pageid
        }
    }
    catch {
        Write-Host "Erreur API Wikipedia : $_" -ForegroundColor Red
        return @()
    }
}

function Obtenir-Entite-Wikipedia {

    param($ID)

    # Récupère les données de l'article via MediaWiki API
    $URL = "https://fr.wikipedia.org/w/api.php?action=query&titles=$ID&prop=extracts&exintro&explaintext&format=json"

    try {
        $Resultat = Invoke-RestMethod -Uri $URL -UseBasicParsing
        return $Resultat.query.pages.Values[0]
    }
    catch {
        Write-Host "Erreur API Wikipedia : $_" -ForegroundColor Red
        return $null
    }
}

function Afficher-Resultats {

    param($Resultats)

    Clear-Host

    Write-Host ""
    Write-Host "RESULTATS"
    Write-Host ""

    $Index = 1

    foreach ($r in $Resultats) {

        # Nettoyage : suppression des entités HTML
        $TitreNettoye = $r.title -replace '<span class="searchmatch">.*?</span>', ''
        
        Write-Host "$Index - $TitreNettoye" -ForegroundColor Yellow

        if ($r.snippet) {
            # Nettoyage du snippet aussi
            $SnippetNettoye = $r.snippet -replace '<span class="searchmatch">.*?</span>', ''
            Write-Host "    $SnippetNettoye"
        }

        Write-Host ""

        $Index++
    }

    Write-Host "0 - RETOUR"
}

function Afficher-Fiche {

    param($Resultat)

    Clear-Host

    Write-Host ""
    Write-Host "========================================================" -ForegroundColor Green
    Write-Host "                       RESULTAT" -ForegroundColor Green
    Write-Host "========================================================" -ForegroundColor Green
    Write-Host ""

    # Nettoyage du titre
    $TitreNettoye = $Resultat.title -replace '<span class="searchmatch">.*?</span>', ''

    Write-Host "TITRE :" -ForegroundColor Yellow
    Write-Host $TitreNettoye

    Write-Host ""

    Write-Host "DESCRIPTION :" -ForegroundColor Yellow

    if ($Resultat.extract) {
        # Tronquer si trop long (max 300 caractères + ...)
        $Desc = $Resultat.extract
        if ($Desc.Length -gt 300) {
            $Desc = $Desc.Substring(0, 297) + "..."
        }
        Write-Host $Desc
    }
    else {
        Write-Host "AUCUNE DESCRIPTION."
    }

    Write-Host ""

    Write-Host "IDENTIFIANT :" -ForegroundColor Yellow
    Write-Host $Resultat.pageid

    Write-Host ""

    Write-Host "URL :" -ForegroundColor Yellow
    Write-Host "https://fr.wikipedia.org/wiki/$($TitreNettoye)"

    Ajouter-Historique $TitreNettoye $Resultat.pageid

    Write-Host ""
    Write-Host "-----------------------------------------------------"
    Write-Host "[F] FAVORI"
    Write-Host "[ENTREE] RETOUR"
    Write-Host ""

    $Choix = Read-Host

    if ($Choix -eq "F")
    {
        Ajouter-Favori $TitreNettoye $Resultat.pageid
    }
}

function Afficher-Favoris {

    Clear-Host

    Write-Host ""
    Write-Host "FAVORIS"
    Write-Host ""

    try {

        $Fav = Get-Content $FavorisFile -Raw | ConvertFrom-Json

        foreach ($F in $Fav)
        {
            Write-Host "- $($F.Titre)"
        }
    }
    catch {}

    Read-Host "`nENTREE POUR CONTINUER"
}

function Afficher-Historique {

    Clear-Host

    Write-Host ""
    Write-Host "HISTORIQUE"
    Write-Host ""

    try {

        $Hist = Get-Content $HistoriqueFile -Raw | ConvertFrom-Json

        $Hist |
        Sort-Object Date -Descending |
        Select-Object -First 30 |
        ForEach-Object {

            Write-Host "- $($_.Titre)"
        }
    }
    catch {}

    Read-Host "`nENTREE POUR CONTINUER"
}

do {

    Afficher-Entete

    Write-Host "1 - RECHERCHE LIBRE"
    Write-Host ""
    Write-Host "2 - DECOUVERTE ALEATOIRE"
    Write-Host ""
    Write-Host "3 - FAVORIS"
    Write-Host ""
    Write-Host "4 - HISTORIQUE"
    Write-Host ""
    Write-Host "0 - QUITTER"
    Write-Host ""

    $Choix = Read-Host "CHOIX"

    switch ($Choix)
    {
        "1" {

            $Recherche = Read-Host "RECHERCHE"

            $R = Rechercher-Wikipedia $Recherche

            if ($R.Count -eq 0)
            {
                Read-Host "AUCUN RESULTAT"
                continue
            }

            Afficher-Resultats $R

            $Num = Read-Host "SELECTION"

            if ($Num -eq "0") { continue }

            $Index = [int]$Num - 1

            if ($Index -lt $R.Count)
            {
                Afficher-Fiche $R[$Index]
            }
        }

        "2" {

            $Themes = @(
                "psychologie",
                "biais cognitif",
                "neuroscience",
                "memoire",
                "emotion",
                "intelligence",
                "apprentissage",
                "Bandura",
                "Piaget",
                "Milgram",
                "conformisme"
            )

            $Mot = Get-Random $Themes

            $R = Rechercher-Wikipedia $Mot

            if ($R.Count -gt 0)
            {
                Afficher-Fiche (Get-Random $R)
            }
        }

        "3" {
            Afficher-Favoris
        }

        "4" {
            Afficher-Historique
        }

    }

} while ($Choix -ne "0")