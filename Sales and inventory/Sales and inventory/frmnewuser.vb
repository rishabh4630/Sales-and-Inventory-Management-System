Imports System.Data.SqlClient

Public Class frmnewuser

    Private Sub frmnewuser_Load(ByVal sender As System.Object, ByVal e As System.EventArgs) Handles MyBase.Load
        Theme.Apply(Me)
    End Sub

    Private Sub btncreate_Click(ByVal sender As System.Object, ByVal e As System.EventArgs) Handles btncreate.Click
        If txtuser.Text.Trim() = "" Or txtpwd.Text = "" Or txtcpwd.Text = "" Then
            MsgBox("enter the details", MsgBoxStyle.Information, "invalid")
        ElseIf txtpwd.Text <> txtcpwd.Text Then
            MsgBox("confirm the password", MsgBoxStyle.Exclamation, "confirm")
        Else
            Try
                Con.Close()
                Con.Open()
                ' username must be unique
                qry = "select count(*) from tbl_login where username=@u"
                cmd = New SqlCommand(qry, Con)
                cmd.Parameters.AddWithValue("@u", txtuser.Text.Trim())
                If Convert.ToInt32(cmd.ExecuteScalar()) > 0 Then
                    Con.Close()
                    MsgBox("This username already exists. Please choose another one.", MsgBoxStyle.Exclamation, "newuser")
                    Exit Sub
                End If
                qry = "insert into tbl_login(username,password) values (@u,@p)"
                cmd = New SqlCommand(qry, Con)
                cmd.Parameters.AddWithValue("@u", txtuser.Text.Trim())
                cmd.Parameters.AddWithValue("@p", txtpwd.Text)
                cmd.ExecuteNonQuery()
                Con.Close()
                MsgBox("user created", MsgBoxStyle.Information, "newuser")
                txtuser.Clear()
                txtpwd.Clear()
                txtcpwd.Clear()
                Me.Hide()
                frmlogin.Show()
            Catch ex As Exception
                Con.Close()
                MsgBox(ex.Message, MsgBoxStyle.Critical, "Database error")
            End Try
        End If
    End Sub

    Private Sub btncancel_Click(ByVal sender As System.Object, ByVal e As System.EventArgs) Handles btncancel.Click
        Me.Hide()
        frmlogin.Show()
    End Sub

    ' closing the window with the X button goes back to the login screen
    Private Sub frmnewuser_FormClosing(ByVal sender As Object, ByVal e As System.Windows.Forms.FormClosingEventArgs) Handles Me.FormClosing
        If e.CloseReason = CloseReason.UserClosing Then
            e.Cancel = True
            Me.Hide()
            frmlogin.Show()
        End If
    End Sub
End Class
