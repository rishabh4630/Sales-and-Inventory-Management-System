Imports System.Data.SqlClient

Public Class frmmain

    Private Const LOW_STOCK As Integer = 10

    Private pnlHeader As Panel
    Private lblHello As Label
    Private lblDate As Label
    Private lblLive As Label
    Private liveWeather As String = ""
    Private liveRate As String = ""
    Private qrImage As Image
    Private qrData As String = ""
    Private lblProducts As Label
    Private lblCategories As Label
    Private lblLow As Label
    Private lblValue As Label
    Private statusMain As StatusStrip
    Private lblUser As ToolStripStatusLabel
    Private lblClock As ToolStripStatusLabel
    Private WithEvents tmrClock As Timer
    Private loggingOut As Boolean = False

    ' ------------------------------------------------------------------
    '  Start-up: premium theme + dashboard + extra menu items
    ' ------------------------------------------------------------------
    Private Sub frmmain_Load(ByVal sender As System.Object, ByVal e As System.EventArgs) Handles MyBase.Load
        BuildMenus()
        BuildDashboard()
        BuildStatusBar()
        Theme.Apply(Me)

        ' layout order: menu (top) > header (top) > status (bottom) > MDI area (fill)
        pnlHeader.SendToBack()
        statusMain.SendToBack()
        MenuStrip1.SendToBack()

        tmrClock = New Timer
        tmrClock.Interval = 1000
        tmrClock.Enabled = True
        UpdateClock()
        RefreshStats()
        FetchLive()
    End Sub

    Private Sub BuildMenus()
        Dim mnuAnalytics As New ToolStripMenuItem("ANALYTICS")
        AddHandler mnuAnalytics.Click, AddressOf Analytics_Click
        MenuStrip1.Items.Add(mnuAnalytics)

        Dim mnuTools As New ToolStripMenuItem("TOOLS")
        Dim miQr As New ToolStripMenuItem("PRODUCT QR CODE")
        AddHandler miQr.Click, AddressOf Qr_Click
        Dim miRefresh As New ToolStripMenuItem("REFRESH DASHBOARD")
        Dim miLow As New ToolStripMenuItem("LOW STOCK ALERT")
        Dim miExport As New ToolStripMenuItem("EXPORT PRODUCTS (CSV)")
        Dim miAbout As New ToolStripMenuItem("ABOUT")
        AddHandler miRefresh.Click, AddressOf Refresh_Click
        AddHandler miLow.Click, AddressOf LowStock_Click
        AddHandler miExport.Click, AddressOf Export_Click
        AddHandler miAbout.Click, AddressOf About_Click
        mnuTools.DropDownItems.Add(miRefresh)
        mnuTools.DropDownItems.Add(miLow)
        mnuTools.DropDownItems.Add(miExport)
        mnuTools.DropDownItems.Add(miQr)
        mnuTools.DropDownItems.Add(New ToolStripSeparator)
        mnuTools.DropDownItems.Add(miAbout)
        MenuStrip1.Items.Add(mnuTools)

        Dim mnuLogout As New ToolStripMenuItem("LOGOUT")
        mnuLogout.Alignment = ToolStripItemAlignment.Right
        AddHandler mnuLogout.Click, AddressOf Logout_Click
        MenuStrip1.Items.Add(mnuLogout)
    End Sub

    Private Sub BuildDashboard()
        pnlHeader = New Panel
        pnlHeader.Dock = DockStyle.Top
        pnlHeader.Height = 150
        pnlHeader.BackColor = Theme.Canvas
        pnlHeader.Padding = New Padding(16, 70, 16, 12)
        pnlHeader.Tag = "keep"

        lblHello = New Label
        lblHello.AutoSize = True
        lblHello.Font = New Font("Segoe UI Semibold", 16.0!)
        lblHello.ForeColor = Theme.TextMain
        lblHello.BackColor = Color.Transparent
        lblHello.Location = New Point(22, 10)
        lblHello.Text = "Dashboard"
        lblHello.Tag = "keep"

        lblDate = New Label
        lblDate.AutoSize = True
        lblDate.Font = New Font("Segoe UI", 9.5!)
        lblDate.ForeColor = Theme.TextMuted
        lblDate.BackColor = Color.Transparent
        lblDate.Location = New Point(25, 42)
        lblDate.Text = "Here is how your inventory looks right now"
        lblDate.Tag = "keep"

        Dim tlp As New TableLayoutPanel
        tlp.Dock = DockStyle.Fill
        tlp.ColumnCount = 4
        tlp.RowCount = 1
        tlp.ColumnStyles.Add(New ColumnStyle(SizeType.Percent, 25.0!))
        tlp.ColumnStyles.Add(New ColumnStyle(SizeType.Percent, 25.0!))
        tlp.ColumnStyles.Add(New ColumnStyle(SizeType.Percent, 25.0!))
        tlp.ColumnStyles.Add(New ColumnStyle(SizeType.Percent, 25.0!))
        tlp.RowStyles.Add(New RowStyle(SizeType.Percent, 100.0!))
        tlp.BackColor = Color.Transparent
        tlp.Tag = "keep"

        lblProducts = MakeCard(tlp, 0, "TOTAL PRODUCTS", Theme.Accent)
        lblCategories = MakeCard(tlp, 1, "CATEGORIES", Theme.Warning)
        lblLow = MakeCard(tlp, 2, "LOW STOCK (UNDER " & LOW_STOCK & ")", Theme.Danger)
        lblValue = MakeCard(tlp, 3, "STOCK VALUE (AT COST)", Theme.Success)

        lblLive = New Label
        lblLive.AutoSize = True
        lblLive.Font = New Font("Segoe UI", 9.5!)
        lblLive.ForeColor = Theme.Accent
        lblLive.BackColor = Color.Transparent
        lblLive.Location = New Point(600, 16)
        lblLive.Text = ""
        lblLive.Tag = "keep"
        pnlHeader.Controls.Add(lblLive)
        AddHandler pnlHeader.Resize, AddressOf HeaderResize

        pnlHeader.Controls.Add(tlp)
        pnlHeader.Controls.Add(lblHello)
        pnlHeader.Controls.Add(lblDate)
        Me.Controls.Add(pnlHeader)
    End Sub

    Private Function MakeCard(ByVal host As TableLayoutPanel, ByVal col As Integer, ByVal caption As String, ByVal accentColor As Color) As Label
        Dim card As New Panel
        card.Dock = DockStyle.Fill
        card.Margin = New Padding(6, 0, 6, 0)
        card.BackColor = Color.White
        card.Tag = "keep"

        Dim strip As New Panel
        strip.Dock = DockStyle.Left
        strip.Width = 5
        strip.BackColor = accentColor
        strip.Tag = "keep"

        Dim val As New Label
        val.AutoSize = True
        val.Font = New Font("Segoe UI Semibold", 18.0!)
        val.ForeColor = Theme.TextMain
        val.BackColor = Color.Transparent
        val.Location = New Point(18, 6)
        val.Text = "-"
        val.Tag = "keep"

        Dim cap As New Label
        cap.AutoSize = True
        cap.Font = New Font("Segoe UI", 8.0!)
        cap.ForeColor = Theme.TextMuted
        cap.BackColor = Color.Transparent
        cap.Location = New Point(20, 42)
        cap.Text = caption
        cap.Tag = "keep"

        card.Controls.Add(val)
        card.Controls.Add(cap)
        card.Controls.Add(strip)
        host.Controls.Add(card, col, 0)
        Return val
    End Function

    Private Sub BuildStatusBar()
        statusMain = New StatusStrip
        statusMain.Dock = DockStyle.Bottom
        statusMain.SizingGrip = False

        lblUser = New ToolStripStatusLabel
        lblUser.Spring = True
        lblUser.TextAlign = ContentAlignment.MiddleLeft
        If currentUser = "" Then
            lblUser.Text = "  Signed in"
        Else
            lblUser.Text = "  Signed in as  " & currentUser
        End If

        lblClock = New ToolStripStatusLabel
        lblClock.TextAlign = ContentAlignment.MiddleRight

        statusMain.Items.Add(lblUser)
        statusMain.Items.Add(lblClock)
        Me.Controls.Add(statusMain)
    End Sub

    ' ------------------------------------------------------------------
    '  Dashboard numbers (own connection so the shared Con is never disturbed)
    ' ------------------------------------------------------------------
    Private Function Scalar(ByVal sql As String) As Object
        Dim c As New SqlConnection(Con.ConnectionString & ";Connect Timeout=3")
        Try
            c.Open()
            Dim k As New SqlCommand(sql, c)
            Return k.ExecuteScalar()
        Catch
            Return Nothing
        Finally
            c.Close()
        End Try
    End Function

    Private Function Show1(ByVal v As Object) As String
        If v Is Nothing OrElse IsDBNull(v) Then Return "-"
        Return Convert.ToString(v)
    End Function

    Public Sub RefreshStats()
        If Me.IsDisposed OrElse loggingOut Then Exit Sub
        Dim v As Object = Scalar("select count(*) from tbl_product")
        If v Is Nothing Then
            lblProducts.Text = "-"
            lblCategories.Text = "-"
            lblLow.Text = "-"
            lblValue.Text = "-"
            Exit Sub
        End If
        lblProducts.Text = Show1(v)
        lblCategories.Text = Show1(Scalar("select count(distinct cat_name) from tbl_product"))

        v = Scalar("select count(*) from tbl_product where convert(float, qty) < " & LOW_STOCK)
        lblLow.Text = Show1(v)
        If v IsNot Nothing AndAlso Not IsDBNull(v) AndAlso Convert.ToInt32(v) > 0 Then
            lblLow.ForeColor = Theme.Danger
        Else
            lblLow.ForeColor = Theme.TextMain
        End If

        v = Scalar("select isnull(sum(convert(float, qty) * convert(float, price)), 0) from tbl_product")
        If v Is Nothing OrElse IsDBNull(v) Then
            lblValue.Text = "-"
        Else
            lblValue.Text = ChrW(8377) & " " & Convert.ToDouble(v).ToString("N0")
        End If
    End Sub

    Private Sub UpdateClock()
        lblClock.Text = DateTime.Now.ToString("ddd, dd MMM yyyy   hh:mm:ss tt") & "  "
    End Sub

    Private Sub tmrClock_Tick(ByVal sender As Object, ByVal e As System.EventArgs) Handles tmrClock.Tick
        UpdateClock()
    End Sub

    Private Sub frmmain_MdiChildActivate(ByVal sender As Object, ByVal e As System.EventArgs) Handles Me.MdiChildActivate
        RefreshStats()
    End Sub

    ' ------------------------------------------------------------------
    '  Free online APIs (no API key needed)
    '    Open-Meteo   -> live weather
    '    open.er-api  -> USD/INR exchange rate
    '    qrserver     -> QR code image
    ' ------------------------------------------------------------------
    Private Sub HeaderResize(ByVal sender As Object, ByVal e As System.EventArgs)
        lblLive.Left = pnlHeader.ClientSize.Width - lblLive.Width - 24
    End Sub

    Private Sub UpdateLive()
        Dim t As String = liveWeather
        If liveRate <> "" Then
            If t <> "" Then t &= "     |     "
            t &= liveRate
        End If
        lblLive.Text = t
        HeaderResize(Nothing, Nothing)
    End Sub

    Private Sub FetchLive()
        Try
            System.Net.ServicePointManager.SecurityProtocol = CType(3072, System.Net.SecurityProtocolType)
        Catch
        End Try
        Try
            Dim w1 As New System.Net.WebClient
            AddHandler w1.DownloadStringCompleted, AddressOf Weather_Done
            w1.DownloadStringAsync(New Uri("https://api.open-meteo.com/v1/forecast?latitude=" & CityLat & "&longitude=" & CityLon & "&current_weather=true"))
            Dim w2 As New System.Net.WebClient
            AddHandler w2.DownloadStringCompleted, AddressOf Rate_Done
            w2.DownloadStringAsync(New Uri("https://open.er-api.com/v6/latest/USD"))
        Catch
        End Try
    End Sub

    Private Sub Weather_Done(ByVal sender As Object, ByVal e As System.Net.DownloadStringCompletedEventArgs)
        If Me.IsDisposed OrElse e.Error IsNot Nothing OrElse e.Cancelled Then Exit Sub
        Dim m As System.Text.RegularExpressions.Match = System.Text.RegularExpressions.Regex.Match(e.Result, """temperature"":\s*(-?[0-9.]+)")
        If m.Success Then
            liveWeather = CityName & "  " & m.Groups(1).Value & ChrW(176) & "C"
            UpdateLive()
        End If
    End Sub

    Private Sub Rate_Done(ByVal sender As Object, ByVal e As System.Net.DownloadStringCompletedEventArgs)
        If Me.IsDisposed OrElse e.Error IsNot Nothing OrElse e.Cancelled Then Exit Sub
        Dim m As System.Text.RegularExpressions.Match = System.Text.RegularExpressions.Regex.Match(e.Result, """INR"":\s*([0-9.]+)")
        If m.Success Then
            usdInr = Double.Parse(m.Groups(1).Value, System.Globalization.CultureInfo.InvariantCulture)
            liveRate = "1 USD = " & ChrW(8377) & " " & usdInr.ToString("N2")
            UpdateLive()
        End If
    End Sub

    Private Sub Analytics_Click(ByVal sender As Object, ByVal e As System.EventArgs)
        With frmanalytics
            .MdiParent = Me
            .WindowState = FormWindowState.Normal
            .Show()
            .BringToFront()
        End With
    End Sub

    Private Sub Qr_Click(ByVal sender As Object, ByVal e As System.EventArgs)
        Dim pname1 As String = InputBox("Enter the product name to create its QR code:", "Product QR code")
        If pname1 Is Nothing OrElse pname1.Trim() = "" Then Exit Sub
        qrData = "Product: " & pname1.Trim()
        Try
            Dim c As New SqlConnection(Con.ConnectionString & ";Connect Timeout=3")
            c.Open()
            Dim k As New SqlCommand("select top 1 p_name, sprice, qty from tbl_product where p_name=@n", c)
            k.Parameters.AddWithValue("@n", pname1.Trim())
            Dim r As SqlDataReader = k.ExecuteReader
            If r.Read() Then
                qrData = "Product: " & Convert.ToString(r(0)) & " | Price: " & Convert.ToString(r(1)) & " | Stock: " & Convert.ToString(r(2))
            End If
            r.Close()
            c.Close()
        Catch
        End Try
        Try
            System.Net.ServicePointManager.SecurityProtocol = CType(3072, System.Net.SecurityProtocolType)
        Catch
        End Try
        Try
            Dim wc As New System.Net.WebClient
            Dim bytes() As Byte = wc.DownloadData("https://api.qrserver.com/v1/create-qr-code/?size=320x320&margin=10&data=" & Uri.EscapeDataString(qrData))
            qrImage = Image.FromStream(New System.IO.MemoryStream(bytes))
        Catch ex As Exception
            MsgBox("Could not create the QR code. Check your internet connection." & vbCrLf & vbCrLf & ex.Message, MsgBoxStyle.Exclamation, "QR code")
            Exit Sub
        End Try

        Dim f As New Form
        f.Text = "QR code - " & pname1.Trim()
        f.FormBorderStyle = FormBorderStyle.FixedDialog
        f.MaximizeBox = False
        f.MinimizeBox = False
        f.StartPosition = FormStartPosition.CenterParent
        f.ClientSize = New Size(340, 420)
        Dim pb As New PictureBox
        pb.Image = qrImage
        pb.SizeMode = PictureBoxSizeMode.Zoom
        pb.BackColor = Color.White
        pb.Location = New Point(10, 10)
        pb.Size = New Size(320, 320)
        Dim cap As New Label
        cap.AutoSize = False
        cap.Location = New Point(10, 336)
        cap.Size = New Size(320, 30)
        cap.Text = qrData
        cap.TextAlign = ContentAlignment.MiddleCenter
        Dim sv As New Button
        sv.Text = "Save as image"
        sv.Location = New Point(10, 374)
        sv.Size = New Size(320, 34)
        AddHandler sv.Click, AddressOf QrSave_Click
        f.Controls.Add(pb)
        f.Controls.Add(cap)
        f.Controls.Add(sv)
        Theme.Apply(f)
        f.ShowDialog(Me)
    End Sub

    Private Sub QrSave_Click(ByVal sender As Object, ByVal e As System.EventArgs)
        If qrImage Is Nothing Then Exit Sub
        Dim dlg As New SaveFileDialog
        dlg.Filter = "PNG image (*.png)|*.png"
        dlg.FileName = "product_qr.png"
        If dlg.ShowDialog() = System.Windows.Forms.DialogResult.OK Then
            qrImage.Save(dlg.FileName, System.Drawing.Imaging.ImageFormat.Png)
        End If
    End Sub

    ' ------------------------------------------------------------------
    '  Extra menu actions
    ' ------------------------------------------------------------------
    Private Sub Refresh_Click(ByVal sender As Object, ByVal e As System.EventArgs)
        RefreshStats()
        FetchLive()
    End Sub

    Private Sub LowStock_Click(ByVal sender As Object, ByVal e As System.EventArgs)
        Try
            Dim c As New SqlConnection(Con.ConnectionString & ";Connect Timeout=5")
            c.Open()
            Dim k As New SqlCommand("select p_name, qty from tbl_product where convert(float, qty) < " & LOW_STOCK & " order by convert(float, qty)", c)
            Dim r As SqlDataReader = k.ExecuteReader
            Dim sb As New System.Text.StringBuilder
            Dim n As Integer = 0
            While r.Read()
                n += 1
                If n <= 25 Then sb.AppendLine("   " & Convert.ToString(r(0)) & "  -  " & Convert.ToString(r(1)) & " left")
            End While
            r.Close()
            c.Close()
            If n = 0 Then
                MsgBox("All products are well stocked.", MsgBoxStyle.Information, "Low stock alert")
            Else
                MsgBox(n & " product(s) are running low (below " & LOW_STOCK & " units):" & vbCrLf & vbCrLf & sb.ToString(), MsgBoxStyle.Exclamation, "Low stock alert")
            End If
        Catch ex As Exception
            MsgBox(ex.Message, MsgBoxStyle.Critical, "Low stock alert")
        End Try
    End Sub

    Private Function Csv(ByVal s As String) As String
        If s Is Nothing Then s = ""
        Return """" & s.Replace("""", """""") & """"
    End Function

    Private Sub Export_Click(ByVal sender As Object, ByVal e As System.EventArgs)
        Dim dlg As New SaveFileDialog
        dlg.Filter = "CSV file (*.csv)|*.csv"
        dlg.FileName = "products_" & DateTime.Now.ToString("yyyyMMdd") & ".csv"
        If dlg.ShowDialog() <> System.Windows.Forms.DialogResult.OK Then Exit Sub
        Try
            Dim c As New SqlConnection(Con.ConnectionString & ";Connect Timeout=5")
            Dim da As New SqlDataAdapter("select cat_id, cat_name, p_name, qty, mesure, price, sprice from tbl_product", c)
            Dim dt As New DataTable
            da.Fill(dt)
            Dim sb As New System.Text.StringBuilder
            Dim names As New List(Of String)
            For Each col As DataColumn In dt.Columns
                names.Add(Csv(col.ColumnName))
            Next
            sb.AppendLine(String.Join(",", names.ToArray()))
            For Each row As DataRow In dt.Rows
                Dim cells As New List(Of String)
                For Each v As Object In row.ItemArray
                    cells.Add(Csv(Convert.ToString(v)))
                Next
                sb.AppendLine(String.Join(",", cells.ToArray()))
            Next
            System.IO.File.WriteAllText(dlg.FileName, sb.ToString(), System.Text.Encoding.UTF8)
            MsgBox(dt.Rows.Count & " products exported successfully.", MsgBoxStyle.Information, "Export")
        Catch ex As Exception
            MsgBox(ex.Message, MsgBoxStyle.Critical, "Export")
        End Try
    End Sub

    Private Sub About_Click(ByVal sender As Object, ByVal e As System.EventArgs)
        MsgBox("SALES & INVENTORY  -  Premium Edition" & vbCrLf & vbCrLf & _
               "Manage products, suppliers, customer orders and stock" & vbCrLf & _
               "from one clean workspace.", MsgBoxStyle.Information, "About")
    End Sub

    Private Sub Logout_Click(ByVal sender As Object, ByVal e As System.EventArgs)
        If MsgBox("Do you want to sign out?", MsgBoxStyle.YesNo Or MsgBoxStyle.Question, "Logout") = MsgBoxResult.No Then Exit Sub
        loggingOut = True
        currentUser = ""
        tmrClock.Enabled = False
        For Each f As Form In Me.MdiChildren
            f.Close()
        Next
        Me.Close()
        frmlogin.ResetForm()
        frmlogin.Show()
    End Sub

    Private Sub frmmain_FormClosed(ByVal sender As Object, ByVal e As System.Windows.Forms.FormClosedEventArgs) Handles Me.FormClosed
        If Not loggingOut Then Application.Exit()
    End Sub

    ' ------------------------------------------------------------------
    '  Original menu handlers
    ' ------------------------------------------------------------------
    Private Sub mnu_category_Click(ByVal sender As System.Object, ByVal e As System.EventArgs) Handles mnu_category.Click
        With frmcategory
            .MdiParent = Me
            .WindowState = FormWindowState.Normal
            .Show()
            .BringToFront()
        End With
    End Sub

    Private Sub mnu_product_Click(ByVal sender As System.Object, ByVal e As System.EventArgs) Handles mnu_product.Click
        With frmproduct
            .MdiParent = Me
            .WindowState = FormWindowState.Normal
            .Show()
            .BringToFront()
        End With
    End Sub

    Private Sub mnu_supplier_Click(ByVal sender As System.Object, ByVal e As System.EventArgs) Handles mnu_supplier.Click
        With frmsupplier
            .MdiParent = Me
            .WindowState = FormWindowState.Normal
            .Show()
            .BringToFront()
        End With
    End Sub

    Private Sub mnu_search_Click(ByVal sender As System.Object, ByVal e As System.EventArgs) Handles mnu_search.Click
        With frmsearch
            .MdiParent = Me
            .WindowState = FormWindowState.Normal
            .Show()
            .BringToFront()
        End With
    End Sub

    Private Sub CUSTOMERORDERSToolStripMenuItem_Click(ByVal sender As System.Object, ByVal e As System.EventArgs) Handles CUSTOMERORDERSToolStripMenuItem.Click
        With frmpurchase
            .MdiParent = Me
            .WindowState = FormWindowState.Normal
            .Show()
            .BringToFront()
        End With
    End Sub

    Private Sub SUPPLIERORDERToolStripMenuItem_Click(ByVal sender As System.Object, ByVal e As System.EventArgs) Handles SUPPLIERORDERToolStripMenuItem.Click
        status = "YES"
        With frmsupplierorder
            .MdiParent = Me
            .WindowState = FormWindowState.Normal
            .Show()
            .BringToFront()
        End With
    End Sub

End Class
