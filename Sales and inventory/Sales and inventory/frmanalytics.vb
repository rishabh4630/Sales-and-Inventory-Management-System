Imports System.Data.SqlClient
Imports System.Windows.Forms.DataVisualization.Charting

' Analytics: stock charts by category + stock value in INR / USD / EUR / GBP (free open.er-api.com rates)
Public Class frmanalytics
    Inherits System.Windows.Forms.Form

    Private chartMain As Chart
    Private btnQty As Button
    Private btnVal As Button
    Private btnRefresh As Button
    Private lblInr As Label
    Private lblUsd As Label
    Private lblEur As Label
    Private lblGbp As Label
    Private lblNote As Label
    Private dt As DataTable
    Private totalValue As Double = 0
    Private showValue As Boolean = False

    Public Sub New()
        MyBase.New()
        Me.Text = "ANALYTICS"
        Me.ClientSize = New Size(900, 540)
        BuildUi()
    End Sub

    Private Sub BuildUi()
        chartMain = New Chart
        chartMain.Dock = DockStyle.Fill
        chartMain.BackColor = Color.White
        Dim ca As New ChartArea("main")
        ca.AxisX.MajorGrid.Enabled = False
        ca.AxisY.MajorGrid.LineColor = Theme.BorderGrey
        ca.AxisX.LabelStyle.Font = New Font("Segoe UI", 9.0!)
        ca.AxisY.LabelStyle.Font = New Font("Segoe UI", 9.0!)
        chartMain.ChartAreas.Add(ca)
        Dim ttl As New Title("Stock by category")
        ttl.Font = New Font("Segoe UI Semibold", 12.0!)
        ttl.ForeColor = Theme.TextMain
        chartMain.Titles.Add(ttl)
        Me.Controls.Add(chartMain)

        Dim pnlRight As New Panel
        pnlRight.Dock = DockStyle.Right
        pnlRight.Width = 270
        pnlRight.Tag = "canvas"
        lblInr = MakeRow(pnlRight, 16, "STOCK VALUE (INR)", Theme.Accent)
        lblUsd = MakeRow(pnlRight, 96, "IN US DOLLARS (USD)", Theme.Success)
        lblEur = MakeRow(pnlRight, 176, "IN EURO (EUR)", Theme.Warning)
        lblGbp = MakeRow(pnlRight, 256, "IN POUND (GBP)", Theme.Danger)
        lblNote = New Label
        lblNote.AutoSize = False
        lblNote.Location = New Point(16, 340)
        lblNote.Size = New Size(238, 60)
        lblNote.Font = New Font("Segoe UI", 8.5!)
        lblNote.ForeColor = Theme.TextMuted
        lblNote.Text = "Live exchange rates from open.er-api.com (free). Needs internet."
        lblNote.Tag = "keep"
        pnlRight.Controls.Add(lblNote)
        Me.Controls.Add(pnlRight)

        Dim pnlTop As New Panel
        pnlTop.Dock = DockStyle.Top
        pnlTop.Height = 54
        pnlTop.Tag = "canvas"
        btnQty = New Button
        btnQty.Text = "Quantity"
        btnQty.Size = New Size(120, 32)
        btnQty.Location = New Point(16, 11)
        btnVal = New Button
        btnVal.Text = "Value (INR)"
        btnVal.Size = New Size(120, 32)
        btnVal.Location = New Point(146, 11)
        btnRefresh = New Button
        btnRefresh.Text = "Refresh"
        btnRefresh.Size = New Size(100, 32)
        btnRefresh.Location = New Point(276, 11)
        pnlTop.Controls.Add(btnQty)
        pnlTop.Controls.Add(btnVal)
        pnlTop.Controls.Add(btnRefresh)
        Me.Controls.Add(pnlTop)

        AddHandler btnQty.Click, AddressOf Qty_Click
        AddHandler btnVal.Click, AddressOf Val_Click
        AddHandler btnRefresh.Click, AddressOf Refresh_Click
    End Sub

    Private Function MakeRow(ByVal host As Panel, ByVal y As Integer, ByVal caption As String, ByVal accentColor As Color) As Label
        Dim card As New Panel
        card.Location = New Point(16, y)
        card.Size = New Size(238, 68)
        card.BackColor = Color.White
        card.Tag = "keep"
        Dim strip As New Panel
        strip.Dock = DockStyle.Left
        strip.Width = 5
        strip.BackColor = accentColor
        strip.Tag = "keep"
        Dim v As New Label
        v.AutoSize = True
        v.Font = New Font("Segoe UI Semibold", 16.0!)
        v.ForeColor = Theme.TextMain
        v.Location = New Point(16, 6)
        v.Text = "-"
        v.Tag = "keep"
        Dim c As New Label
        c.AutoSize = True
        c.Font = New Font("Segoe UI", 8.0!)
        c.ForeColor = Theme.TextMuted
        c.Location = New Point(18, 42)
        c.Text = caption
        c.Tag = "keep"
        card.Controls.Add(v)
        card.Controls.Add(c)
        card.Controls.Add(strip)
        host.Controls.Add(card)
        Return v
    End Function

    Private Sub frmanalytics_Load(ByVal sender As System.Object, ByVal e As System.EventArgs) Handles MyBase.Load
        Theme.Apply(Me)
        LoadData()
        DrawChart()
        FetchRates()
    End Sub

    Private Sub LoadData()
        dt = New DataTable
        totalValue = 0
        Try
            Dim c As New SqlConnection(Con.ConnectionString & ";Connect Timeout=4")
            Dim da As New SqlDataAdapter("select cat_name, sum(convert(float, qty)) as q, sum(convert(float, qty) * convert(float, price)) as v from tbl_product group by cat_name order by cat_name", c)
            da.Fill(dt)
            For Each r As DataRow In dt.Rows
                If Not IsDBNull(r(2)) Then totalValue += Convert.ToDouble(r(2))
            Next
        Catch ex As Exception
            lblNote.Text = "Could not read the database: " & ex.Message
        End Try
        lblInr.Text = ChrW(8377) & " " & totalValue.ToString("N0")
    End Sub

    Private Sub DrawChart()
        chartMain.Series.Clear()
        Dim s As New Series("data")
        s.ChartType = SeriesChartType.Column
        s.Color = Theme.Accent
        s.IsValueShownAsLabel = True
        s("PixelPointWidth") = "42"
        Dim idx As Integer = 1
        If showValue Then idx = 2
        For Each r As DataRow In dt.Rows
            Dim v As Double = 0
            If Not IsDBNull(r(idx)) Then v = Convert.ToDouble(r(idx))
            s.Points.AddXY(Convert.ToString(r(0)), Math.Round(v, 0))
        Next
        chartMain.Series.Add(s)
        If showValue Then
            chartMain.Titles(0).Text = "Stock value by category (INR)"
        Else
            chartMain.Titles(0).Text = "Stock quantity by category"
        End If
    End Sub

    Private Sub Qty_Click(ByVal sender As Object, ByVal e As System.EventArgs)
        showValue = False
        DrawChart()
    End Sub

    Private Sub Val_Click(ByVal sender As Object, ByVal e As System.EventArgs)
        showValue = True
        DrawChart()
    End Sub

    Private Sub Refresh_Click(ByVal sender As Object, ByVal e As System.EventArgs)
        LoadData()
        DrawChart()
        FetchRates()
    End Sub

    Private Sub FetchRates()
        Try
            System.Net.ServicePointManager.SecurityProtocol = CType(3072, System.Net.SecurityProtocolType)
        Catch
        End Try
        Try
            Dim wc As New System.Net.WebClient
            AddHandler wc.DownloadStringCompleted, AddressOf Rates_Done
            wc.DownloadStringAsync(New Uri("https://open.er-api.com/v6/latest/INR"))
        Catch
        End Try
    End Sub

    Private Function Rate(ByVal json As String, ByVal code As String) As Double
        Dim m As System.Text.RegularExpressions.Match = System.Text.RegularExpressions.Regex.Match(json, """" & code & """:\s*([0-9.]+)")
        If Not m.Success Then Return 0
        Return Double.Parse(m.Groups(1).Value, System.Globalization.CultureInfo.InvariantCulture)
    End Function

    Private Sub Rates_Done(ByVal sender As Object, ByVal e As System.Net.DownloadStringCompletedEventArgs)
        If Me.IsDisposed Then Exit Sub
        If e.Error IsNot Nothing OrElse e.Cancelled Then
            lblNote.Text = "Live rates unavailable (check your internet connection)."
            Exit Sub
        End If
        Dim usd As Double = Rate(e.Result, "USD")
        Dim eur As Double = Rate(e.Result, "EUR")
        Dim gbp As Double = Rate(e.Result, "GBP")
        If usd > 0 Then lblUsd.Text = "$ " & (totalValue * usd).ToString("N0")
        If eur > 0 Then lblEur.Text = ChrW(8364) & " " & (totalValue * eur).ToString("N0")
        If gbp > 0 Then lblGbp.Text = ChrW(163) & " " & (totalValue * gbp).ToString("N0")
        lblNote.Text = "Live exchange rates from open.er-api.com (free). Updated " & DateTime.Now.ToString("hh:mm tt") & "."
    End Sub
End Class
