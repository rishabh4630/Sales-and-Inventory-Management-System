<Global.Microsoft.VisualBasic.CompilerServices.DesignerGenerated()> _
Partial Class frmlogin
    Inherits System.Windows.Forms.Form

    'Form overrides dispose to clean up the component list.
    <System.Diagnostics.DebuggerNonUserCode()> _
    Protected Overrides Sub Dispose(ByVal disposing As Boolean)
        Try
            If disposing AndAlso components IsNot Nothing Then
                components.Dispose()
            End If
        Finally
            MyBase.Dispose(disposing)
        End Try
    End Sub

    'Required by the Windows Form Designer
    Private components As System.ComponentModel.IContainer

    'NOTE: The following procedure is required by the Windows Form Designer
    'It can be modified using the Windows Form Designer.  
    'Do not modify it using the code editor.
    <System.Diagnostics.DebuggerStepThrough()> _
    Private Sub InitializeComponent()
        Me.components = New System.ComponentModel.Container
        Me.pnlSide = New System.Windows.Forms.Panel
        Me.lblver = New System.Windows.Forms.Label
        Me.lblquote = New System.Windows.Forms.Label
        Me.lbltag = New System.Windows.Forms.Label
        Me.pnlLine = New System.Windows.Forms.Panel
        Me.lblbrand2 = New System.Windows.Forms.Label
        Me.lblbrand1 = New System.Windows.Forms.Label
        Me.Panel1 = New System.Windows.Forms.Panel
        Me.lblwelcome = New System.Windows.Forms.Label
        Me.lblsub = New System.Windows.Forms.Label
        Me.Label1 = New System.Windows.Forms.Label
        Me.txtusername = New System.Windows.Forms.TextBox
        Me.Label2 = New System.Windows.Forms.Label
        Me.txtpassword = New System.Windows.Forms.TextBox
        Me.btnok = New System.Windows.Forms.Button
        Me.btncancel = New System.Windows.Forms.Button
        Me.btnnewuser = New System.Windows.Forms.Button
        Me.pgbar = New System.Windows.Forms.ProgressBar
        Me.lblnum = New System.Windows.Forms.Label
        Me.lblpcntg = New System.Windows.Forms.Label
        Me.Timer1 = New System.Windows.Forms.Timer(Me.components)
        Me.pnlSide.SuspendLayout()
        Me.Panel1.SuspendLayout()
        Me.SuspendLayout()
        '
        'pnlSide
        '
        Me.pnlSide.BackColor = System.Drawing.Color.FromArgb(CType(CType(15, Byte), Integer), CType(CType(23, Byte), Integer), CType(CType(42, Byte), Integer))
        Me.pnlSide.Controls.Add(Me.lblquote)
        Me.pnlSide.Controls.Add(Me.lblver)
        Me.pnlSide.Controls.Add(Me.lbltag)
        Me.pnlSide.Controls.Add(Me.pnlLine)
        Me.pnlSide.Controls.Add(Me.lblbrand2)
        Me.pnlSide.Controls.Add(Me.lblbrand1)
        Me.pnlSide.Dock = System.Windows.Forms.DockStyle.Left
        Me.pnlSide.Location = New System.Drawing.Point(0, 0)
        Me.pnlSide.Name = "pnlSide"
        Me.pnlSide.Size = New System.Drawing.Size(300, 470)
        Me.pnlSide.TabIndex = 0
        Me.pnlSide.Tag = "keep"
        '
        'lblbrand1
        '
        Me.lblbrand1.AutoSize = True
        Me.lblbrand1.BackColor = System.Drawing.Color.Transparent
        Me.lblbrand1.Font = New System.Drawing.Font("Segoe UI", 28.0!, System.Drawing.FontStyle.Bold)
        Me.lblbrand1.ForeColor = System.Drawing.Color.White
        Me.lblbrand1.Location = New System.Drawing.Point(28, 120)
        Me.lblbrand1.Name = "lblbrand1"
        Me.lblbrand1.Size = New System.Drawing.Size(100, 50)
        Me.lblbrand1.TabIndex = 0
        Me.lblbrand1.Tag = "keep"
        Me.lblbrand1.UseMnemonic = False
        Me.lblbrand1.Text = "SALES &"
        '
        'lblbrand2
        '
        Me.lblbrand2.AutoSize = True
        Me.lblbrand2.BackColor = System.Drawing.Color.Transparent
        Me.lblbrand2.Font = New System.Drawing.Font("Segoe UI", 28.0!, System.Drawing.FontStyle.Bold)
        Me.lblbrand2.ForeColor = System.Drawing.Color.FromArgb(CType(CType(129, Byte), Integer), CType(CType(140, Byte), Integer), CType(CType(248, Byte), Integer))
        Me.lblbrand2.Location = New System.Drawing.Point(28, 170)
        Me.lblbrand2.Name = "lblbrand2"
        Me.lblbrand2.Size = New System.Drawing.Size(100, 50)
        Me.lblbrand2.TabIndex = 1
        Me.lblbrand2.Tag = "keep"
        Me.lblbrand2.Text = "INVENTORY"
        '
        'pnlLine
        '
        Me.pnlLine.BackColor = System.Drawing.Color.FromArgb(CType(CType(79, Byte), Integer), CType(CType(70, Byte), Integer), CType(CType(229, Byte), Integer))
        Me.pnlLine.Location = New System.Drawing.Point(34, 236)
        Me.pnlLine.Name = "pnlLine"
        Me.pnlLine.Size = New System.Drawing.Size(60, 4)
        Me.pnlLine.TabIndex = 2
        Me.pnlLine.Tag = "keep"
        '
        'lbltag
        '
        Me.lbltag.BackColor = System.Drawing.Color.Transparent
        Me.lbltag.Font = New System.Drawing.Font("Segoe UI", 10.0!)
        Me.lbltag.ForeColor = System.Drawing.Color.FromArgb(CType(CType(148, Byte), Integer), CType(CType(163, Byte), Integer), CType(CType(184, Byte), Integer))
        Me.lbltag.Location = New System.Drawing.Point(32, 256)
        Me.lbltag.Name = "lbltag"
        Me.lbltag.Size = New System.Drawing.Size(240, 70)
        Me.lbltag.TabIndex = 3
        Me.lbltag.Tag = "keep"
        Me.lbltag.Text = "Stock, orders and suppliers - everything in one clean workspace."
        '
        'lblquote
        '
        Me.lblquote.BackColor = System.Drawing.Color.Transparent
        Me.lblquote.Font = New System.Drawing.Font("Segoe UI", 9.5!, System.Drawing.FontStyle.Italic)
        Me.lblquote.ForeColor = System.Drawing.Color.FromArgb(CType(CType(203, Byte), Integer), CType(CType(213, Byte), Integer), CType(CType(225, Byte), Integer))
        Me.lblquote.Location = New System.Drawing.Point(32, 336)
        Me.lblquote.Name = "lblquote"
        Me.lblquote.Size = New System.Drawing.Size(240, 80)
        Me.lblquote.TabIndex = 5
        Me.lblquote.Tag = "keep"
        Me.lblquote.Text = "Loading thought of the day..."
        Me.lblquote.UseMnemonic = False
        '
        'lblver
        '
        Me.lblver.AutoSize = True
        Me.lblver.BackColor = System.Drawing.Color.Transparent
        Me.lblver.Font = New System.Drawing.Font("Segoe UI", 8.5!)
        Me.lblver.ForeColor = System.Drawing.Color.FromArgb(CType(CType(100, Byte), Integer), CType(CType(116, Byte), Integer), CType(CType(139, Byte), Integer))
        Me.lblver.Location = New System.Drawing.Point(32, 430)
        Me.lblver.Name = "lblver"
        Me.lblver.Size = New System.Drawing.Size(100, 15)
        Me.lblver.TabIndex = 4
        Me.lblver.Tag = "keep"
        Me.lblver.Text = "Premium Edition  |  v2.0"
        '
        'Panel1
        '
        Me.Panel1.BackColor = System.Drawing.Color.White
        Me.Panel1.Controls.Add(Me.lblnum)
        Me.Panel1.Controls.Add(Me.lblpcntg)
        Me.Panel1.Controls.Add(Me.pgbar)
        Me.Panel1.Controls.Add(Me.btnnewuser)
        Me.Panel1.Controls.Add(Me.btncancel)
        Me.Panel1.Controls.Add(Me.btnok)
        Me.Panel1.Controls.Add(Me.txtpassword)
        Me.Panel1.Controls.Add(Me.Label2)
        Me.Panel1.Controls.Add(Me.txtusername)
        Me.Panel1.Controls.Add(Me.Label1)
        Me.Panel1.Controls.Add(Me.lblsub)
        Me.Panel1.Controls.Add(Me.lblwelcome)
        Me.Panel1.Dock = System.Windows.Forms.DockStyle.Fill
        Me.Panel1.Location = New System.Drawing.Point(300, 0)
        Me.Panel1.Name = "Panel1"
        Me.Panel1.Size = New System.Drawing.Size(440, 470)
        Me.Panel1.TabIndex = 1
        Me.Panel1.Tag = "keep"
        '
        'lblwelcome
        '
        Me.lblwelcome.AutoSize = True
        Me.lblwelcome.Font = New System.Drawing.Font("Segoe UI Semibold", 20.0!)
        Me.lblwelcome.ForeColor = System.Drawing.Color.FromArgb(CType(CType(15, Byte), Integer), CType(CType(23, Byte), Integer), CType(CType(42, Byte), Integer))
        Me.lblwelcome.Location = New System.Drawing.Point(40, 56)
        Me.lblwelcome.Name = "lblwelcome"
        Me.lblwelcome.Size = New System.Drawing.Size(100, 37)
        Me.lblwelcome.TabIndex = 0
        Me.lblwelcome.Tag = "keep"
        Me.lblwelcome.Text = "Welcome back"
        '
        'lblsub
        '
        Me.lblsub.AutoSize = True
        Me.lblsub.Font = New System.Drawing.Font("Segoe UI", 9.5!)
        Me.lblsub.ForeColor = System.Drawing.Color.FromArgb(CType(CType(100, Byte), Integer), CType(CType(116, Byte), Integer), CType(CType(139, Byte), Integer))
        Me.lblsub.Location = New System.Drawing.Point(43, 98)
        Me.lblsub.Name = "lblsub"
        Me.lblsub.Size = New System.Drawing.Size(100, 17)
        Me.lblsub.TabIndex = 1
        Me.lblsub.Tag = "keep"
        Me.lblsub.Text = "Sign in to continue to your dashboard"
        '
        'Label1
        '
        Me.Label1.AutoSize = True
        Me.Label1.Font = New System.Drawing.Font("Segoe UI Semibold", 9.0!)
        Me.Label1.ForeColor = System.Drawing.Color.FromArgb(CType(CType(51, Byte), Integer), CType(CType(65, Byte), Integer), CType(CType(85, Byte), Integer))
        Me.Label1.Location = New System.Drawing.Point(43, 150)
        Me.Label1.Name = "Label1"
        Me.Label1.Size = New System.Drawing.Size(56, 13)
        Me.Label1.TabIndex = 2
        Me.Label1.Tag = "keep"
        Me.Label1.Text = "USERNAME"
        '
        'txtusername
        '
        Me.txtusername.BackColor = System.Drawing.Color.FromArgb(CType(CType(248, Byte), Integer), CType(CType(250, Byte), Integer), CType(CType(252, Byte), Integer))
        Me.txtusername.Font = New System.Drawing.Font("Segoe UI", 12.0!)
        Me.txtusername.Location = New System.Drawing.Point(43, 172)
        Me.txtusername.Name = "txtusername"
        Me.txtusername.Size = New System.Drawing.Size(340, 29)
        Me.txtusername.TabIndex = 0
        '
        'Label2
        '
        Me.Label2.AutoSize = True
        Me.Label2.Font = New System.Drawing.Font("Segoe UI Semibold", 9.0!)
        Me.Label2.ForeColor = System.Drawing.Color.FromArgb(CType(CType(51, Byte), Integer), CType(CType(65, Byte), Integer), CType(CType(85, Byte), Integer))
        Me.Label2.Location = New System.Drawing.Point(43, 220)
        Me.Label2.Name = "Label2"
        Me.Label2.Size = New System.Drawing.Size(52, 13)
        Me.Label2.TabIndex = 4
        Me.Label2.Tag = "keep"
        Me.Label2.Text = "PASSWORD"
        '
        'txtpassword
        '
        Me.txtpassword.BackColor = System.Drawing.Color.FromArgb(CType(CType(248, Byte), Integer), CType(CType(250, Byte), Integer), CType(CType(252, Byte), Integer))
        Me.txtpassword.Font = New System.Drawing.Font("Segoe UI", 12.0!)
        Me.txtpassword.Location = New System.Drawing.Point(43, 242)
        Me.txtpassword.Name = "txtpassword"
        Me.txtpassword.PasswordChar = Global.Microsoft.VisualBasic.ChrW(8226)
        Me.txtpassword.Size = New System.Drawing.Size(340, 29)
        Me.txtpassword.TabIndex = 1
        '
        'btnok
        '
        Me.btnok.Location = New System.Drawing.Point(43, 296)
        Me.btnok.Name = "btnok"
        Me.btnok.Size = New System.Drawing.Size(340, 42)
        Me.btnok.TabIndex = 2
        Me.btnok.Tag = "primary"
        Me.btnok.Text = "SIGN IN"
        Me.btnok.UseVisualStyleBackColor = True
        '
        'btncancel
        '
        Me.btncancel.Location = New System.Drawing.Point(43, 350)
        Me.btncancel.Name = "btncancel"
        Me.btncancel.Size = New System.Drawing.Size(160, 32)
        Me.btncancel.TabIndex = 3
        Me.btncancel.Tag = "ghost"
        Me.btncancel.Text = "Clear"
        Me.btncancel.UseVisualStyleBackColor = True
        '
        'btnnewuser
        '
        Me.btnnewuser.Location = New System.Drawing.Point(223, 350)
        Me.btnnewuser.Name = "btnnewuser"
        Me.btnnewuser.Size = New System.Drawing.Size(160, 32)
        Me.btnnewuser.TabIndex = 4
        Me.btnnewuser.Tag = "ghost"
        Me.btnnewuser.Text = "Create account"
        Me.btnnewuser.UseVisualStyleBackColor = True
        '
        'pgbar
        '
        Me.pgbar.Location = New System.Drawing.Point(43, 412)
        Me.pgbar.Name = "pgbar"
        Me.pgbar.Size = New System.Drawing.Size(250, 10)
        Me.pgbar.TabIndex = 5
        Me.pgbar.Visible = False
        '
        'lblnum
        '
        Me.lblnum.AutoSize = True
        Me.lblnum.Font = New System.Drawing.Font("Segoe UI", 8.5!)
        Me.lblnum.ForeColor = System.Drawing.Color.FromArgb(CType(CType(79, Byte), Integer), CType(CType(70, Byte), Integer), CType(CType(229, Byte), Integer))
        Me.lblnum.Location = New System.Drawing.Point(300, 408)
        Me.lblnum.Name = "lblnum"
        Me.lblnum.Size = New System.Drawing.Size(13, 13)
        Me.lblnum.TabIndex = 6
        Me.lblnum.Tag = "keep"
        Me.lblnum.Text = "0"
        Me.lblnum.Visible = False
        '
        'lblpcntg
        '
        Me.lblpcntg.AutoSize = True
        Me.lblpcntg.Font = New System.Drawing.Font("Segoe UI", 8.5!)
        Me.lblpcntg.ForeColor = System.Drawing.Color.FromArgb(CType(CType(79, Byte), Integer), CType(CType(70, Byte), Integer), CType(CType(229, Byte), Integer))
        Me.lblpcntg.Location = New System.Drawing.Point(322, 408)
        Me.lblpcntg.Name = "lblpcntg"
        Me.lblpcntg.Size = New System.Drawing.Size(15, 13)
        Me.lblpcntg.TabIndex = 7
        Me.lblpcntg.Tag = "keep"
        Me.lblpcntg.Text = "%  loading workspace"
        Me.lblpcntg.Visible = False
        '
        'Timer1
        '
        Me.Timer1.Interval = 20
        '
        'frmlogin
        '
        Me.AcceptButton = Me.btnok
        Me.AutoScaleMode = System.Windows.Forms.AutoScaleMode.None
        Me.BackColor = System.Drawing.Color.White
        Me.ClientSize = New System.Drawing.Size(740, 470)
        Me.Controls.Add(Me.Panel1)
        Me.Controls.Add(Me.pnlSide)
        Me.FormBorderStyle = System.Windows.Forms.FormBorderStyle.FixedSingle
        Me.MaximizeBox = False
        Me.Name = "frmlogin"
        Me.StartPosition = System.Windows.Forms.FormStartPosition.CenterScreen
        Me.Text = "Sales && Inventory - Sign in"
        Me.pnlSide.ResumeLayout(False)
        Me.pnlSide.PerformLayout()
        Me.Panel1.ResumeLayout(False)
        Me.Panel1.PerformLayout()
        Me.ResumeLayout(False)

    End Sub
    Friend WithEvents pnlSide As System.Windows.Forms.Panel
    Friend WithEvents lblver As System.Windows.Forms.Label
    Friend WithEvents lblquote As System.Windows.Forms.Label
    Friend WithEvents lbltag As System.Windows.Forms.Label
    Friend WithEvents pnlLine As System.Windows.Forms.Panel
    Friend WithEvents lblbrand2 As System.Windows.Forms.Label
    Friend WithEvents lblbrand1 As System.Windows.Forms.Label
    Friend WithEvents lblwelcome As System.Windows.Forms.Label
    Friend WithEvents lblsub As System.Windows.Forms.Label
    Friend WithEvents Panel1 As System.Windows.Forms.Panel
    Friend WithEvents txtpassword As System.Windows.Forms.TextBox
    Friend WithEvents Label2 As System.Windows.Forms.Label
    Friend WithEvents txtusername As System.Windows.Forms.TextBox
    Friend WithEvents Label1 As System.Windows.Forms.Label
    Friend WithEvents btncancel As System.Windows.Forms.Button
    Friend WithEvents btnok As System.Windows.Forms.Button
    Friend WithEvents pgbar As System.Windows.Forms.ProgressBar
    Friend WithEvents Timer1 As System.Windows.Forms.Timer
    Friend WithEvents lblnum As System.Windows.Forms.Label
    Friend WithEvents lblpcntg As System.Windows.Forms.Label
    Friend WithEvents btnnewuser As System.Windows.Forms.Button

End Class
