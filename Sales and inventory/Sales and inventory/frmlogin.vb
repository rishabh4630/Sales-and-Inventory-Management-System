Imports System.Data.SqlClient
Public Class frmlogin

    Private Sub frmlogin_Load(ByVal sender As System.Object, ByVal e As System.EventArgs) Handles MyBase.Load
        Theme.Apply(Me)
        Me.BackColor = Color.White
        txtusername.Focus()
        LoadQuote()
    End Sub

    ' thought of the day - free ZenQuotes API (no key); falls back to a default line when offline
    Private Sub LoadQuote()
        lblquote.Text = ChrW(8220) & "The secret of getting ahead is getting started." & ChrW(8221)
        Try
            System.Net.ServicePointManager.SecurityProtocol = CType(3072, System.Net.SecurityProtocolType)
            Dim wc As New System.Net.WebClient
            AddHandler wc.DownloadStringCompleted, AddressOf Quote_Done
            wc.DownloadStringAsync(New Uri("https://zenquotes.io/api/random"))
        Catch
        End Try
    End Sub

    Private Sub Quote_Done(ByVal sender As Object, ByVal e As System.Net.DownloadStringCompletedEventArgs)
        If Me.IsDisposed OrElse e.Error IsNot Nothing OrElse e.Cancelled Then Exit Sub
        Try
            Dim m As System.Text.RegularExpressions.Match = System.Text.RegularExpressions.Regex.Match(e.Result, """q"":""(.*?)"",""a"":""(.*?)""")
            If m.Success Then
                lblquote.Text = ChrW(8220) & System.Text.RegularExpressions.Regex.Unescape(m.Groups(1).Value) & ChrW(8221) & vbCrLf & "- " & System.Text.RegularExpressions.Regex.Unescape(m.Groups(2).Value)
            End If
        Catch
        End Try
    End Sub

    Private Sub btncancel_Click(ByVal sender As System.Object, ByVal e As System.EventArgs) Handles btncancel.Click
        clear()
    End Sub

    Private Sub btnok_Click(ByVal sender As System.Object, ByVal e As System.EventArgs) Handles btnok.Click
        If txtusername.Text.Trim() = "" Or txtpassword.Text = "" Then
            MsgBox("Please enter your username and password.", MsgBoxStyle.Information, "Sign in")
            Exit Sub
        End If
        Try
            Con.Close()
            Con.Open()
            ' parameterised query - protects the login from SQL injection
            qry = "select * from tbl_login where username=@u and password=@p"
            cmd = New SqlCommand(qry, Con)
            cmd.Parameters.AddWithValue("@u", txtusername.Text.Trim())
            cmd.Parameters.AddWithValue("@p", txtpassword.Text)
            dr = cmd.ExecuteReader
            If dr.Read = True Then
                currentUser = txtusername.Text.Trim()
                dr.Close()
                Con.Close()
                clear()
                btnok.Enabled = False
                btncancel.Enabled = False
                btnnewuser.Enabled = False
                pgbar.Visible = True
                pgbar.Value = 0
                lblnum.Visible = True
                lblpcntg.Visible = True
                Timer1.Enabled = True
            Else
                dr.Close()
                Con.Close()
                MsgBox("Login failed. Please check your username and password.", MsgBoxStyle.Critical, "INVALID")
                txtpassword.Clear()
                txtpassword.Focus()
            End If
        Catch ex As Exception
            Con.Close()
            MsgBox("Could not connect to the database." & vbCrLf & vbCrLf & ex.Message & vbCrLf & vbCrLf & _
                   "Check the server name in general.vb (Public Con ...).", MsgBoxStyle.Critical, "Database error")
        End Try
    End Sub

    Sub clear()
        txtusername.Clear()
        txtpassword.Clear()
        txtusername.Focus()
    End Sub

    ' called by the main window after logout
    Public Sub ResetForm()
        Timer1.Enabled = False
        pgbar.Value = 0
        pgbar.Visible = False
        lblnum.Visible = False
        lblpcntg.Visible = False
        btnok.Enabled = True
        btncancel.Enabled = True
        btnnewuser.Enabled = True
        clear()
    End Sub

    Private Sub Timer1_Tick(ByVal sender As System.Object, ByVal e As System.EventArgs) Handles Timer1.Tick
        If pgbar.Value >= 100 Then
            Timer1.Enabled = False
            Me.Hide()
            ResetForm()
            frmmain.Show()
        Else
            pgbar.Value = pgbar.Value + 2
            lblnum.Text = pgbar.Value
        End If
    End Sub

    Private Sub btnnewuser_Click(ByVal sender As System.Object, ByVal e As System.EventArgs) Handles btnnewuser.Click
        Me.Hide()
        frmnewuser.Show()
    End Sub
End Class
