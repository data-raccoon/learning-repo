param(
    [Parameter(Mandatory = $true)]
    [string]$Path,

    [string]$BackupPath,

    [ValidateRange(0, 1000000000000)]
    [int64]$TargetBalanceCents = 1,

    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'

function New-ChildElement {
    param(
        [System.Xml.XmlDocument]$Document,
        [System.Xml.XmlElement]$Parent,
        [string]$Name,
        [string]$Value
    )

    $child = $Document.CreateElement($Name)
    $child.InnerText = $Value
    $Parent.AppendChild($child) | Out-Null
}

function New-VirtualDeposit {
    param(
        [System.Xml.XmlDocument]$Document,
        [string]$Uuid,
        [string]$Date,
        [string]$Amount,
        [string]$UpdatedAt,
        [string]$Note
    )

    $node = $Document.CreateElement('account-transaction')
    New-ChildElement $Document $node 'uuid' $Uuid
    New-ChildElement $Document $node 'date' $Date
    New-ChildElement $Document $node 'currencyCode' 'EUR'
    New-ChildElement $Document $node 'amount' $Amount
    New-ChildElement $Document $node 'shares' '0'
    New-ChildElement $Document $node 'note' $Note
    New-ChildElement $Document $node 'updatedAt' $UpdatedAt
    New-ChildElement $Document $node 'type' 'DEPOSIT'
    return $node
}

function Set-ChildText {
    param(
        [System.Xml.XmlElement]$Parent,
        [string]$Name,
        [string]$Value
    )

    $child = $Parent.SelectSingleNode("./$Name")
    if ($null -eq $child) {
        throw "Erwartetes Element fehlt: $Name in $($Parent.uuid)"
    }
    $child.InnerText = $Value
}

function Get-VirtualDepositSourceUuid {
    param([System.Xml.XmlElement]$Node)

    $note = [string]$Node.note
    if ($note -match '^Virtuelle (Vorfinanzierung|Minimalfinanzierung) Kauf (.+)$') {
        return $Matches[2]
    }
    if ($note -match '^Virtuelle Minimalfinanzierung vor [A-Z_]+ (.+)$') {
        return $Matches[1]
    }
    return ''
}

function Get-UnresolvedReferenceCount {
    param([System.Xml.XmlDocument]$Document)

    $unresolved = 0
    foreach ($referenceNode in $Document.SelectNodes('//account/transactions/account-transaction[@reference]')) {
        if ($null -eq $referenceNode.SelectSingleNode([string]$referenceNode.reference)) {
            $unresolved++
        }
    }
    return $unresolved
}

function Test-VirtualDeposit {
    param([System.Xml.XmlElement]$Node)

    return [string]$Node.type -eq 'DEPOSIT' -and
        [string]$Node.note -match '^Virtuelle (Vorfinanzierung|Minimalfinanzierung) '
}

function Get-CashAmountCents {
    param(
        [System.Xml.XmlElement]$Node,
        [string]$Context
    )

    $value = [string]$Node.amount
    if ($value -notmatch '^\d+$') {
        throw "Ungültiger Centbetrag in ${Context}: $value"
    }
    return [int64]$value
}

function Add-CashEvent {
    param(
        [System.Collections.ArrayList]$Events,
        [string]$Date,
        [string]$Type,
        [int64]$AmountCents,
        [string]$SourceUuid,
        [string]$SourceLabel
    )

    if ([string]::IsNullOrWhiteSpace($Date)) {
        throw "Cashflow ohne Datum: $SourceLabel $SourceUuid"
    }
    if ($AmountCents -lt 0) {
        throw "Negativer XML-Betrag in $SourceLabel ${SourceUuid}: $AmountCents"
    }

    $direction = switch ($Type) {
        'DEPOSIT' { 1 }
        'DIVIDENDS' { 1 }
        'SELL' { 1 }
        'BUY' { -1 }
        'FEES' { -1 }
        'REMOVAL' { -1 }
        default { throw "Unbekannter Cashflow-Typ $Type in $SourceLabel $SourceUuid" }
    }

    [void]$Events.Add([PSCustomObject]@{
        Date = $Date
        Type = $Type
        AmountCents = $direction * $AmountCents
        SourceUuid = $SourceUuid
        SourceLabel = $SourceLabel
    })
}

function Get-CashEvents {
    param(
        [System.Xml.XmlDocument]$Document,
        [switch]$ExcludeVirtualDeposits
    )

    $account = $Document.SelectSingleNode('//account[uuid="e6e78370-2e56-434b-8e42-a124027c16bd"]')
    $portfolio = $Document.SelectSingleNode('//portfolio[uuid="ee75e63f-eaaf-4e55-aa5d-cc1809482e7b"]')
    $events = New-Object System.Collections.ArrayList
    $inlineAccountUuids = @{}

    foreach ($portfolioTransaction in $portfolio.SelectNodes('./transactions/portfolio-transaction')) {
        $type = [string]$portfolioTransaction.type
        $nested = $portfolioTransaction.SelectSingleNode('./crossEntry/accountTransaction')
        if ($type -in @('BUY', 'SELL') -and $null -ne $nested) {
            $inlineAccountUuids[[string]$nested.uuid] = $true
        }
    }

    foreach ($node in $account.SelectNodes('./transactions/account-transaction[type]')) {
        if ($ExcludeVirtualDeposits -and (Test-VirtualDeposit $node)) {
            continue
        }

        $type = [string]$node.type
        $include = $type -in @('DEPOSIT', 'DIVIDENDS', 'FEES', 'REMOVAL')
        if ($type -in @('BUY', 'SELL') -and -not $inlineAccountUuids.ContainsKey([string]$node.uuid)) {
            $include = $true
        }
        if ($include) {
            Add-CashEvent $events ([string]$node.date) $type (Get-CashAmountCents $node "account-transaction $($node.uuid)") ([string]$node.uuid) 'account-transaction'
        }
    }

    foreach ($portfolioTransaction in $portfolio.SelectNodes('./transactions/portfolio-transaction')) {
        $type = [string]$portfolioTransaction.type
        $nested = $portfolioTransaction.SelectSingleNode('./crossEntry/accountTransaction')
        if ($type -notin @('BUY', 'SELL') -or $null -eq $nested) {
            continue
        }

        $date = if ([string]::IsNullOrWhiteSpace([string]$nested.date)) {
            [string]$portfolioTransaction.date
        }
        else {
            [string]$nested.date
        }
        $amountCents = Get-CashAmountCents $nested "crossEntry $($portfolioTransaction.uuid)"
        Add-CashEvent $events $date $type $amountCents ([string]$portfolioTransaction.uuid) 'portfolio-transaction'
    }

    return @($events | Sort-Object `
        @{ Expression = { [datetime]$_.Date }; Ascending = $true }, `
        @{ Expression = { if ($_.AmountCents -ge 0) { 0 } else { 1 } }; Ascending = $true }, `
        @{ Expression = { $_.SourceUuid }; Ascending = $true })
}

function Insert-Chronologically {
    param(
        [System.Xml.XmlElement]$Parent,
        [System.Xml.XmlElement]$Node
    )

    $date = [string]$Node.date
    foreach ($child in $Parent.SelectNodes('./account-transaction')) {
        $childDate = [string]$child.date
        if (-not [string]::IsNullOrWhiteSpace($childDate) -and $childDate -gt $date) {
            [void]$Parent.InsertBefore($Node, $child)
            return
        }
    }
    [void]$Parent.AppendChild($Node)
}

if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
    throw "XML-Datei nicht gefunden: $Path"
}

$raw = Get-Content -LiteralPath $Path -Raw
$document = New-Object System.Xml.XmlDocument
$document.PreserveWhitespace = $true
$document.LoadXml($raw)

$account = $document.SelectSingleNode('//account[uuid="e6e78370-2e56-434b-8e42-a124027c16bd"]')
if ($null -eq $account) {
    throw 'Das erwartete Referenzkonto wurde nicht gefunden.'
}

$portfolio = $document.SelectSingleNode('//portfolio[uuid="ee75e63f-eaaf-4e55-aa5d-cc1809482e7b"]')
if ($null -eq $portfolio) {
    throw 'Das erwartete Portfolio wurde nicht gefunden.'
}

$transactions = $account.SelectSingleNode('./transactions')
$unresolvedReferences = Get-UnresolvedReferenceCount $document
if ($unresolvedReferences -ne 0) {
    throw "Die XML enthält $unresolvedReferences nicht auflösbare Kontotransaktionsreferenzen. Bitte zuerst eine intakte Sicherung verwenden."
}
$existingVirtualDeposits = @($transactions.SelectNodes('./account-transaction[type="DEPOSIT"]') | Where-Object { Test-VirtualDeposit $_ })
$baseEvents = @(Get-CashEvents $document -ExcludeVirtualDeposits)
if ($baseEvents.Count -eq 0) {
    throw 'Keine Cashflow-Buchungen für die Minimalfinanzierung gefunden.'
}

$balanceCents = 0
$plan = @()
foreach ($event in $baseEvents) {
    if ($event.AmountCents -lt 0 -and $balanceCents + $event.AmountCents -lt $TargetBalanceCents) {
        $neededCents = $TargetBalanceCents - ($balanceCents + $event.AmountCents)
        $depositNote = if ($event.Type -eq 'BUY') {
            "Virtuelle Minimalfinanzierung Kauf $($event.SourceUuid)"
        }
        else {
            "Virtuelle Minimalfinanzierung vor $($event.Type) $($event.SourceUuid)"
        }
        $plan += [PSCustomObject]@{
            Date = ([datetime]$event.Date).ToString('yyyy-MM-ddTHH:mm')
            AmountCents = [int64]$neededCents
            Note = $depositNote
            SourceUuid = $event.SourceUuid
            SourceType = $event.Type
        }
        $balanceCents += $neededCents
    }
    $balanceCents += $event.AmountCents
}

$planTotalCents = ($plan | ForEach-Object { $_.AmountCents } | Measure-Object -Sum).Sum

if ($DryRun) {
    [PSCustomObject]@{
        File = $Path
        ExistingVirtualDepositEntries = $existingVirtualDeposits.Count
        ExistingVirtualFundingEur = '{0:N2}' -f ((($existingVirtualDeposits | ForEach-Object { [int64]$_.amount } | Measure-Object -Sum).Sum) / 100)
        CashflowEvents = $baseEvents.Count
        ResultVirtualDepositEntries = $plan.Count
        MinimalVirtualFundingEur = '{0:N2}' -f ($planTotalCents / 100)
        ExpectedEndingBalanceEur = '{0:N2}' -f ($balanceCents / 100)
        TargetBalanceEur = '{0:N2}' -f ($TargetBalanceCents / 100)
        Action = 'DryRun'
    } | Format-List
    exit 0
}

if ([string]::IsNullOrWhiteSpace($BackupPath)) {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $backupDir = Join-Path (Split-Path -Parent $Path) 'backups'
    New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
    $baseName = [System.IO.Path]::GetFileNameWithoutExtension($Path)
    $BackupPath = Join-Path $backupDir "$baseName`__before-minimal-cash-$stamp.xml.bak"
}

if ([System.IO.Path]::GetFullPath($BackupPath) -eq [System.IO.Path]::GetFullPath($Path)) {
    throw 'Backup-Datei und XML-Datei dürfen nicht identisch sein.'
}

Copy-Item -LiteralPath $Path -Destination $BackupPath -Force

$depositBySource = @{}
foreach ($deposit in $existingVirtualDeposits) {
    $sourceUuid = Get-VirtualDepositSourceUuid $deposit
    if ([string]::IsNullOrWhiteSpace($sourceUuid)) {
        continue
    }
    if ($depositBySource.ContainsKey($sourceUuid)) {
        throw "Doppelte virtuelle Finanzierung für Cashflow $sourceUuid"
    }
    $depositBySource[$sourceUuid] = $deposit
}

$planSourceUuids = @{}
foreach ($item in $plan) {
    $planSourceUuids[$item.SourceUuid] = $true
}
$availableDeposits = New-Object System.Collections.ArrayList
foreach ($deposit in $existingVirtualDeposits) {
    $sourceUuid = Get-VirtualDepositSourceUuid $deposit
    if ([string]::IsNullOrWhiteSpace($sourceUuid) -or -not $planSourceUuids.ContainsKey($sourceUuid)) {
        [void]$availableDeposits.Add($deposit)
    }
}

$updatedAt = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ss.fffZ')
$usedDepositUuids = New-Object 'System.Collections.Generic.HashSet[string]'
foreach ($item in $plan) {
    $deposit = $null
    if ($depositBySource.ContainsKey($item.SourceUuid)) {
        $deposit = $depositBySource[$item.SourceUuid]
    }
    elseif ($availableDeposits.Count -gt 0) {
        $deposit = $availableDeposits[0]
        $availableDeposits.RemoveAt(0)
    }
    else {
        $deposit = New-VirtualDeposit $document ([guid]::NewGuid().ToString()) $item.Date ([string]$item.AmountCents) $updatedAt $item.Note
        [void]$transactions.AppendChild($deposit)
    }

    if (-not $deposit.ParentNode) {
        [void]$transactions.AppendChild($deposit)
    }
    Set-ChildText $deposit 'date' $item.Date
    Set-ChildText $deposit 'currencyCode' 'EUR'
    Set-ChildText $deposit 'amount' ([string]$item.AmountCents)
    Set-ChildText $deposit 'shares' '0'
    Set-ChildText $deposit 'note' $item.Note
    Set-ChildText $deposit 'updatedAt' $updatedAt
    Set-ChildText $deposit 'type' 'DEPOSIT'
    [void]$usedDepositUuids.Add([string]$deposit.uuid)
}

foreach ($deposit in $existingVirtualDeposits) {
    if ($usedDepositUuids.Contains([string]$deposit.uuid)) {
        continue
    }
    $siblings = @($transactions.SelectNodes('./account-transaction'))
    $childIndex = [array]::IndexOf($siblings, $deposit) + 1
    if ($childIndex -le 2) {
        throw "Die virtuelle Finanzierung an Position $childIndex darf wegen XML-Referenzen nicht entfernt werden."
    }
    [void]$deposit.ParentNode.RemoveChild($deposit)
}

$document.Save($Path)

$verification = New-Object System.Xml.XmlDocument
$verification.PreserveWhitespace = $true
$verification.Load($Path)
$verifyEvents = @(Get-CashEvents $verification)
$verifyDeposits = @($verification.SelectNodes('//account[uuid="e6e78370-2e56-434b-8e42-a124027c16bd"]/transactions/account-transaction[type="DEPOSIT"]') | Where-Object { Test-VirtualDeposit $_ })
$verifyBalanceCents = 0
$verifyMinimumCents = [int64]::MaxValue
foreach ($event in $verifyEvents) {
    $verifyBalanceCents += $event.AmountCents
    if ($verifyBalanceCents -lt $verifyMinimumCents) {
        $verifyMinimumCents = $verifyBalanceCents
    }
}

if ($verifyDeposits.Count -ne $plan.Count) {
    throw "Validierung fehlgeschlagen: $($verifyDeposits.Count) statt $($plan.Count) virtuelle Minimalfinanzierungen."
}
if ($verifyBalanceCents -lt $TargetBalanceCents) {
    throw 'Validierung fehlgeschlagen: Endkontostand liegt unter dem Zielwert.'
}
if ($verifyMinimumCents -lt $TargetBalanceCents) {
    throw 'Validierung fehlgeschlagen: Kontostand unterschreitet den Zielwert.'
}
$verifyUnresolvedReferences = Get-UnresolvedReferenceCount $verification
if ($verifyUnresolvedReferences -ne 0) {
    throw "Validierung fehlgeschlagen: $verifyUnresolvedReferences Kontotransaktionsreferenzen sind nicht auflösbar."
}

[PSCustomObject]@{
    File = $Path
    Backup = $BackupPath
    ExistingVirtualDepositEntries = $existingVirtualDeposits.Count
    ResultVirtualDepositEntries = $verifyDeposits.Count
    MinimalVirtualFundingEur = '{0:N2}' -f (($verifyDeposits | ForEach-Object { [int64]$_.amount } | Measure-Object -Sum).Sum / 100)
    MinimumBalanceEur = '{0:N2}' -f ($verifyMinimumCents / 100)
    EndingBalanceEur = '{0:N2}' -f ($verifyBalanceCents / 100)
    TargetBalanceEur = '{0:N2}' -f ($TargetBalanceCents / 100)
    UnresolvedReferences = $verifyUnresolvedReferences
    XmlValid = $true
    Action = 'UpdatedAndVerified'
} | Format-List
