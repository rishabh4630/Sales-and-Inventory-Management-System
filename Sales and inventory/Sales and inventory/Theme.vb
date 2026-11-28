Imports System.Drawing
Imports System.Windows.Forms

''' <summary>
''' Premium UI theme for the whole application.
''' Call Theme.Apply(Me) from any form's Load event and every control gets the same modern look.
''' Tip: set a control's Tag to "keep" to skip it, or to "ghost" / "danger" / "success" / "link" for button styles.
''' </summary>
Module Theme
    Public ReadOnly Navy As Color = Color.FromArgb(15, 23, 42)
    Public ReadOnly NavyLight As Color = Color.FromArgb(30, 41, 59)
    Public ReadOnly Slate As Color = Color.FromArgb(51, 65, 85)
    Public ReadOnly Canvas As Color = Color.FromArgb(241, 245, 249)
    Public ReadOnly Surface As Color = Color.White
    Public ReadOnly BorderGrey As Color = Color.FromArgb(226, 232, 240)
    Public ReadOnly TextMain As Color = Color.FromArgb(15, 23, 42)
    Public ReadOnly TextMuted As Color = Color.FromArgb(100, 116, 139)
    Public ReadOnly Accent As Color = Color.FromArgb(79, 70, 229)
    Public ReadOnly AccentHover As Color = Color.FromArgb(67, 56, 202)
    Public ReadOnly AccentSoft As Color = Color.FromArgb(224, 231, 255)
    Public ReadOnly Success As Color = Color.FromArgb(16, 185, 129)
    Public ReadOnly SuccessHover As Color = Color.FromArgb(5, 150, 105)
    Public ReadOnly Danger As Color = Color.FromArgb(239, 68, 68)
    Public ReadOnly DangerHover As Color = Color.FromArgb(220, 38, 38)
    Public ReadOnly Warning As Color = Color.FromArgb(245, 158, 11)

    Public Sub Apply(ByVal root As Control)
        If root Is Nothing Then Return
        If TypeOf root Is Form Then
            Dim f As Form = CType(root, Form)
            f.Font = New Font("Segoe UI", 9.0!)
            f.ForeColor = TextMain
            If f.IsMdiContainer Then
                For Each c As Control In f.Controls
                    If TypeOf c Is MdiClient Then c.BackColor = Canvas
                Next
            Else
                f.BackColor = Canvas
            End If
        End If
        StyleChildren(root)
    End Sub

    Private Function TagOf(ByVal c As Object) As String
        Dim t As Object = Nothing
        If TypeOf c Is Control Then
            t = CType(c, Control).Tag
        End If
        If t Is Nothing Then Return ""
        Return t.ToString().ToLower()
    End Function

    Private Sub StyleChildren(ByVal parent As Control)
        For Each c As Control In parent.Controls
            If TagOf(c) <> "keep" Then StyleControl(c)
            If c.HasChildren AndAlso Not TypeOf c Is DataGridView Then StyleChildren(c)
        Next
    End Sub

    Private Sub StyleControl(ByVal c As Control)
        If TypeOf c Is MenuStrip OrElse TypeOf c Is StatusStrip OrElse TypeOf c Is ToolStrip Then
            StyleStrip(CType(c, ToolStrip))
        ElseIf TypeOf c Is Button Then
            StyleButton(CType(c, Button))
        ElseIf TypeOf c Is TextBox Then
            Dim tb As TextBox = CType(c, TextBox)
            tb.BorderStyle = BorderStyle.FixedSingle
            tb.ForeColor = TextMain
            If tb.ReadOnly Then
                tb.BackColor = Color.FromArgb(248, 250, 252)
            Else
                tb.BackColor = Color.White
            End If
        ElseIf TypeOf c Is ComboBox Then
            Dim cb As ComboBox = CType(c, ComboBox)
            cb.FlatStyle = FlatStyle.Flat
            cb.BackColor = Color.White
            cb.ForeColor = TextMain
        ElseIf TypeOf c Is ListBox Then
            Dim lb As ListBox = CType(c, ListBox)
            lb.BorderStyle = BorderStyle.FixedSingle
            lb.BackColor = Color.White
            lb.ForeColor = TextMain
        ElseIf TypeOf c Is DataGridView Then
            StyleGrid(CType(c, DataGridView))
        ElseIf TypeOf c Is TabControl Then
            StyleTabs(CType(c, TabControl))
        ElseIf TypeOf c Is TabPage Then
            c.BackColor = Canvas
        ElseIf TypeOf c Is GroupBox Then
            c.ForeColor = Accent
        ElseIf TypeOf c Is Panel Then
            Dim t As String = TagOf(c)
            If t = "sidebar" OrElse t = "header" Then
                c.BackColor = Navy
            ElseIf t = "canvas" Then
                c.BackColor = Canvas
            Else
                c.BackColor = Surface
            End If
        ElseIf TypeOf c Is Label Then
            Dim l As Label = CType(c, Label)
            If l.ForeColor.ToArgb() = Color.Red.ToArgb() Then
                l.ForeColor = Danger
            Else
                l.ForeColor = TextMain
            End If
            l.BackColor = Color.Transparent
        ElseIf TypeOf c Is CheckBox OrElse TypeOf c Is RadioButton Then
            c.ForeColor = TextMain
            c.BackColor = Color.Transparent
        End If
    End Sub

    Private Sub StyleButton(ByVal b As Button)
        Dim key As String = (b.Name & " " & b.Text).ToLower()
        Dim role As String = TagOf(b)
        If role = "" Then
            If key.Contains("delete") OrElse key.Contains("remove") Then
                role = "danger"
            ElseIf key.Contains("exit") OrElse key.Contains("cancel") OrElse key.Contains("close") OrElse key.Contains("clear") Then
                role = "ghost"
            ElseIf key.Contains("save") OrElse key.Contains("submit") OrElse key.Contains("create") OrElse key.Contains("deliver") OrElse key.Contains("receiv") Then
                role = "success"
            Else
                role = "primary"
            End If
        End If

        Dim back As Color = Accent
        Dim hover As Color = AccentHover
        Dim fore As Color = Color.White
        Dim borderSize As Integer = 0
        If role = "danger" Then
            back = Danger : hover = DangerHover
        ElseIf role = "success" Then
            back = Success : hover = SuccessHover
        ElseIf role = "ghost" Then
            back = Color.White : hover = Canvas : fore = TextMain : borderSize = 1
        ElseIf role = "link" Then
            back = Color.Transparent : hover = Canvas : fore = Accent
        End If

        b.UseVisualStyleBackColor = False
        b.FlatStyle = FlatStyle.Flat
        b.BackColor = back
        b.ForeColor = fore
        b.FlatAppearance.BorderSize = borderSize
        b.FlatAppearance.BorderColor = BorderGrey
        b.FlatAppearance.MouseOverBackColor = hover
        b.FlatAppearance.MouseDownBackColor = hover
        b.Cursor = Cursors.Hand
        If role <> "link" Then b.Font = New Font("Segoe UI Semibold", 9.0!)
    End Sub

    Private Sub StyleGrid(ByVal g As DataGridView)
        g.BorderStyle = BorderStyle.None
        g.BackgroundColor = Surface
        g.GridColor = BorderGrey
        g.EnableHeadersVisualStyles = False
        g.CellBorderStyle = DataGridViewCellBorderStyle.SingleHorizontal
        g.ColumnHeadersBorderStyle = DataGridViewHeaderBorderStyle.None
        g.RowHeadersVisible = False
        g.AllowUserToResizeRows = False
        g.ColumnHeadersHeightSizeMode = DataGridViewColumnHeadersHeightSizeMode.DisableResizing
        g.ColumnHeadersHeight = 34
        g.RowTemplate.Height = 28
        g.AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.Fill

        g.ColumnHeadersDefaultCellStyle.BackColor = Navy
        g.ColumnHeadersDefaultCellStyle.ForeColor = Color.White
        g.ColumnHeadersDefaultCellStyle.SelectionBackColor = Navy
        g.ColumnHeadersDefaultCellStyle.SelectionForeColor = Color.White
        g.ColumnHeadersDefaultCellStyle.Font = New Font("Segoe UI Semibold", 9.0!)
        g.ColumnHeadersDefaultCellStyle.Alignment = DataGridViewContentAlignment.MiddleLeft
        g.ColumnHeadersDefaultCellStyle.Padding = New Padding(6, 0, 0, 0)

        g.DefaultCellStyle.BackColor = Surface
        g.DefaultCellStyle.ForeColor = TextMain
        g.DefaultCellStyle.SelectionBackColor = AccentSoft
        g.DefaultCellStyle.SelectionForeColor = TextMain
        g.DefaultCellStyle.Padding = New Padding(6, 0, 0, 0)
        g.AlternatingRowsDefaultCellStyle.BackColor = Color.FromArgb(248, 250, 252)
        g.AlternatingRowsDefaultCellStyle.SelectionBackColor = AccentSoft
        g.AlternatingRowsDefaultCellStyle.SelectionForeColor = TextMain
    End Sub

    Private Sub StyleTabs(ByVal tc As TabControl)
        tc.DrawMode = TabDrawMode.OwnerDrawFixed
        tc.SizeMode = TabSizeMode.Fixed
        tc.ItemSize = New Size(150, 34)
        tc.Padding = New Point(16, 6)
        RemoveHandler tc.DrawItem, AddressOf DrawTab
        AddHandler tc.DrawItem, AddressOf DrawTab
    End Sub

    Private Sub DrawTab(ByVal sender As Object, ByVal e As DrawItemEventArgs)
        Dim tc As TabControl = CType(sender, TabControl)
        Dim selected As Boolean = (e.Index = tc.SelectedIndex)
        Dim back As Color = Navy
        If selected Then back = Accent
        Dim br As New SolidBrush(back)
        e.Graphics.FillRectangle(br, e.Bounds)
        br.Dispose()
        TextRenderer.DrawText(e.Graphics, tc.TabPages(e.Index).Text, New Font("Segoe UI Semibold", 9.0!), e.Bounds, Color.White, TextFormatFlags.HorizontalCenter Or TextFormatFlags.VerticalCenter)
    End Sub

    Private Sub StyleStrip(ByVal ts As ToolStrip)
        Dim r As New ToolStripProfessionalRenderer(New PremiumColorTable())
        r.RoundedEdges = False
        ts.Renderer = r
        ts.BackColor = Navy
        ts.ForeColor = Color.White
        ts.Font = New Font("Segoe UI", 9.5!)
        For Each it As ToolStripItem In ts.Items
            StyleStripItem(it)
        Next
    End Sub

    Private Sub StyleStripItem(ByVal it As ToolStripItem)
        it.ForeColor = Color.White
        Dim dd As ToolStripDropDownItem = TryCast(it, ToolStripDropDownItem)
        If dd IsNot Nothing Then
            dd.DropDown.BackColor = NavyLight
            For Each sub1 As ToolStripItem In dd.DropDownItems
                StyleStripItem(sub1)
            Next
        End If
    End Sub
End Module

Friend Class PremiumColorTable
    Inherits ProfessionalColorTable

    Public Overrides ReadOnly Property MenuStripGradientBegin() As Color
        Get
            Return Theme.Navy
        End Get
    End Property
    Public Overrides ReadOnly Property MenuStripGradientEnd() As Color
        Get
            Return Theme.Navy
        End Get
    End Property
    Public Overrides ReadOnly Property ToolStripDropDownBackground() As Color
        Get
            Return Theme.NavyLight
        End Get
    End Property
    Public Overrides ReadOnly Property ImageMarginGradientBegin() As Color
        Get
            Return Theme.NavyLight
        End Get
    End Property
    Public Overrides ReadOnly Property ImageMarginGradientMiddle() As Color
        Get
            Return Theme.NavyLight
        End Get
    End Property
    Public Overrides ReadOnly Property ImageMarginGradientEnd() As Color
        Get
            Return Theme.NavyLight
        End Get
    End Property
    Public Overrides ReadOnly Property MenuItemSelected() As Color
        Get
            Return Theme.Slate
        End Get
    End Property
    Public Overrides ReadOnly Property MenuItemBorder() As Color
        Get
            Return Theme.Slate
        End Get
    End Property
    Public Overrides ReadOnly Property MenuItemSelectedGradientBegin() As Color
        Get
            Return Theme.Slate
        End Get
    End Property
    Public Overrides ReadOnly Property MenuItemSelectedGradientEnd() As Color
        Get
            Return Theme.Slate
        End Get
    End Property
    Public Overrides ReadOnly Property MenuItemPressedGradientBegin() As Color
        Get
            Return Theme.NavyLight
        End Get
    End Property
    Public Overrides ReadOnly Property MenuItemPressedGradientMiddle() As Color
        Get
            Return Theme.NavyLight
        End Get
    End Property
    Public Overrides ReadOnly Property MenuItemPressedGradientEnd() As Color
        Get
            Return Theme.NavyLight
        End Get
    End Property
    Public Overrides ReadOnly Property MenuBorder() As Color
        Get
            Return Theme.Slate
        End Get
    End Property
    Public Overrides ReadOnly Property SeparatorDark() As Color
        Get
            Return Theme.Slate
        End Get
    End Property
    Public Overrides ReadOnly Property SeparatorLight() As Color
        Get
            Return Theme.Slate
        End Get
    End Property
    Public Overrides ReadOnly Property ToolStripBorder() As Color
        Get
            Return Theme.Navy
        End Get
    End Property
    Public Overrides ReadOnly Property StatusStripGradientBegin() As Color
        Get
            Return Theme.Navy
        End Get
    End Property
    Public Overrides ReadOnly Property StatusStripGradientEnd() As Color
        Get
            Return Theme.Navy
        End Get
    End Property
End Class
