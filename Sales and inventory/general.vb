Imports System.Configuration
Imports System.Data.SqlClient
Module general
    ' Connection string lives in App.config (connectionStrings / INVENTORY).
    ' Change Data Source there to your SQL Server Express instance,
    ' e.g. YOUR-PC\SQLEXPRESS — no machine name is hardcoded anymore.
    Public Con As New SqlConnection(ConfigurationManager.ConnectionStrings("INVENTORY").ConnectionString)
    Public qry As String
    Public cmd As SqlCommand
    Public dr As SqlDataReader
    Public adp As SqlDataAdapter
    Public ds As DataSet
    Public qty As Integer
    Public pname As String
    Public status As String
End Module
