-- NexusERP Pro v2.0 SQL Server / MySQL Schema
CREATE TABLE Users (UserID INT PRIMARY KEY IDENTITY(1,1), FullName VARCHAR(100), Username VARCHAR(50) UNIQUE, PasswordHash VARCHAR(255), Role VARCHAR(50));
CREATE TABLE Categories (CategoryID INT PRIMARY KEY IDENTITY(1,1), CategoryName VARCHAR(100) UNIQUE, Description VARCHAR(255));
CREATE TABLE Suppliers (SupplierID INT PRIMARY KEY IDENTITY(1,1), CompanyName VARCHAR(150), ContactPerson VARCHAR(100), Phone VARCHAR(25), Email VARCHAR(100), PinCode VARCHAR(10), City VARCHAR(100), GSTIN VARCHAR(20));
CREATE TABLE Products (ProductID INT PRIMARY KEY IDENTITY(1,1), SKU VARCHAR(50) UNIQUE, ProductName VARCHAR(150), CategoryID INT, SupplierID INT, CostPrice DECIMAL(12,2), SellingPrice DECIMAL(12,2), StockQty INT, ReorderLevel INT);
CREATE TABLE SalesInvoices (InvoiceID VARCHAR(20) PRIMARY KEY, CustomerName VARCHAR(120), CustomerPhone VARCHAR(25), Subtotal DECIMAL(12,2), TaxAmount DECIMAL(12,2), Discount DECIMAL(12,2), GrandTotal DECIMAL(12,2), InvoiceDate DATETIME DEFAULT GETDATE());
CREATE TABLE Deliveries (TrackingID VARCHAR(20) PRIMARY KEY, InvoiceID VARCHAR(20), CustomerName VARCHAR(120), PinCode VARCHAR(10), DeliveryAddress VARCHAR(255), AssignedDriver VARCHAR(100), DispatchDate DATE, DeliveryStatus VARCHAR(40));
CREATE TABLE SupplierPurchaseOrders (PONumber VARCHAR(20) PRIMARY KEY, SupplierID INT, ProductID INT, OrderQty INT, TotalCost DECIMAL(12,2), OrderDate DATE, Status VARCHAR(30));
CREATE TABLE Employees (EmployeeID INT PRIMARY KEY IDENTITY(1,1), FullName VARCHAR(100), Designation VARCHAR(80), Department VARCHAR(80), Phone VARCHAR(25), MonthlySalary DECIMAL(12,2), Status VARCHAR(20));
